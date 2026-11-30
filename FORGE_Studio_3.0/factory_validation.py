"""Validate declarative workflow metadata at the SQLite trust boundary; never execute it."""
import datetime, math, re, urllib.parse

def validate_factory(s):
    def require(ok, message):
        if not ok: raise ValueError(message)
    def text(v,n): return isinstance(v,str) and len(v)<=n
    def scalar(v): return v is None or type(v) is bool or type(v) in (int,float) and math.isfinite(v) or text(v,50000)
    def value(f,v):
        if v is None:return not f.get('required')
        kind=f['type']
        if kind in ('number','currency'):return type(v) in (int,float) and math.isfinite(v)
        if kind=='boolean':return type(v) is bool
        if not text(v,50000) or f.get('required') and not v.strip():return False
        if kind=='select':return v in f['options']
        if kind=='relation':return any(r['id']==v for r in tables[f['target']][1]['records'])
        if kind=='date':
            try:return datetime.date.fromisoformat(v).isoformat()==v
            except ValueError:return False
        if kind=='email':return bool(re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',v))
        if kind=='url':
            try:
                u=urllib.parse.urlsplit(v);return u.scheme in ('http','https') and bool(u.hostname)
            except ValueError:return False
        return kind in ('text','long')
    workflows=s.get('workflows',[])
    require(isinstance(workflows,list) and len(workflows)<=100,'Invalid workflows')
    tables={t['id']:(a,t) for a in s['apps'] for t in a['tables']}; ids=set()
    for w in workflows:
        require(isinstance(w,dict),'Invalid workflow')
        i=w.get('id');require(text(i,100) and bool(i) and i not in ids,'Invalid workflow ID');ids.add(i)
        require(text(w.get('name'),150) and bool(w['name'].strip()) and type(w.get('enabled')) is bool,'Invalid workflow name/state')
        require(w.get('trigger') in ('manual','create','update') and w.get('op') in ('always','eq','ne','lt','le','gt','ge','empty','due') and w.get('action') in ('set','create'),'Invalid workflow operation')
        src=tables.get(w.get('tableId'));dst=tables.get(w.get('target'))
        require(src and dst and src[0]['id']!='forge:leadership:v1' and dst[0]['id']!='forge:leadership:v1' and (w['action']!='set' or w['target']==w['tableId']),'Invalid or protected workflow table')
        cf=next((f for f in src[1]['fields'] if f['id']==w.get('conditionField')),None)
        require(w['op']=='always' or cf,'Missing condition field')
        require(w['op']!='due' or cf['type']=='date' or cf['type']=='formula' and cf.get('resultType')=='date','Date condition expected')
        require('conditionValue' in w and scalar(w['conditionValue']),'Invalid condition value')
        vals=w.get('values');require(isinstance(vals,dict) and bool(vals),'Missing action values');fields={f['id']:f for f in dst[1]['fields']}
        for k,v in vals.items():require(k in fields and fields[k]['type']!='formula' and value(fields[k],v),'Invalid action field/value')
        require(w['action']!='create' or all(not f.get('required') or f['type']=='formula' or k in vals for k,f in fields.items()),'Missing required action field')
    return s
