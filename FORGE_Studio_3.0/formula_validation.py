"""Server-side grammar and dependency validation for FORGE formulas. Never evaluates them."""
import re,json,math
ARITY={'IF':(3,3),'ABS':(1,1),'ROUND':(1,2),'FLOOR':(1,1),'CEIL':(1,1),'SQRT':(1,1),'POW':(2,2),'AND':(2,20),'OR':(2,20),'NOT':(1,1),'COALESCE':(1,20),'TODAY':(0,0),'DATE':(3,3),'DAYS':(2,2),'ADD_DAYS':(2,2),'YEAR':(1,1),'MONTH':(1,1),'DAY':(1,1),'LOOKUP':(2,2),'SUM':(2,3),'COUNT':(1,2),'AVG':(2,3),'MIN':(2,3),'MAX':(2,3)}
AGG={'SUM','COUNT','AVG','MIN','MAX'}
PREC={**dict.fromkeys(['=','==','!=','<>','<','>','<=','>='],1),**dict.fromkeys(['+','-'],2),**dict.fromkeys(['*','/','%'],3),'^':4}
LEX=re.compile(r'(?P<space>\s+)|(?P<field>\[[^\]\r\n]{1,200}\])|(?P<string>"(?:[^"\\\x00-\x1f]|\\["\\/bfnrt]|\\u[0-9a-fA-F]{4})*")|(?P<number>(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)|(?P<name>[A-Za-z_][A-Za-z0-9_]*)|(?P<op><=|>=|!=|==|<>|[+\-*/%^=<>(),])')
def require(ok,msg):
 if not ok:raise ValueError('Formula: '+msg)
def parse(src):
 require(isinstance(src,str) and 0<len(src.strip()) and len(src.encode('utf-16-le','surrogatepass'))//2<=4000,'length')
 tokens=[];i=0
 while i<len(src):
  m=LEX.match(src,i);require(m is not None,'invalid character');i=m.end();k=m.lastgroup;v=m.group()
  if k=='space':continue
  if k=='field':tokens.append(('field',v[1:-1]))
  elif k=='string':tokens.append(('literal',json.loads(v)))
  elif k=='number':
   n=float(v);require(math.isfinite(n),'invalid number');tokens.append(('literal',n))
  elif k=='name':tokens.append(('name',v.upper()))
  else:tokens.append((v,v))
  require(len(tokens)<=500,'token limit')
 tokens.append(('end',None));p=0
 def peek():return tokens[p][0] if p<len(tokens) else 'end'
 def take():
  nonlocal p
  require(p<len(tokens),'unexpected end');t=tokens[p];p+=1;return t
 def need(k):require(peek()==k,'expected '+k);return take()
 def expr(minimum=0,depth=0):
  require(depth<=45,'nesting limit');k,v=take()
  if k in ('literal','field'):a=(k,v)
  elif k in ('+','-'):a=('unary',k,expr(4,depth+1))
  elif k=='(':a=expr(0,depth+1);need(')')
  elif k=='name':
   if v in ('TRUE','FALSE','NULL'):a=('literal',{'TRUE':True,'FALSE':False,'NULL':None}[v])
   else:
    require(v in ARITY,'unknown function');need('(');args=[]
    if peek()!=')':
     while True:
      args.append(expr(0,depth+1))
      if peek()!=',':break
      take()
    need(')');lo,hi=ARITY[v];require(lo<=len(args)<=hi,'arity');a=('call',v,args)
  else:raise ValueError('Formula: expression expected')
  while peek() in PREC and PREC[peek()]>=minimum:
   op=take()[0];a=('bin',op,a,expr(PREC[op]+(0 if op=='^' else 1),depth+1))
  return a
 a=expr();need('end');return a

def validate_formulas(workspace):
 tables={t['id']:t for a in workspace['apps'] for t in a['tables']};fields={f['id']:(t,f) for t in tables.values() for f in t['fields']};edges={}
 def literal(n):
  require(n[0]=='literal' and isinstance(n[1],str),'ID literal required');return n[1]
 for fid,(t,f) in fields.items():
  if f['type']!='formula':continue
  require(f.get('resultType') in ('number','currency','text','date','boolean') and not f.get('required'),'result type')
  require(all(fid not in r['values'] for r in t['records']),'stored computed value')
  deps=set();edges[fid]=deps
  def field(i,table):
   require(i in fields and fields[i][0]['id']==table['id'],'missing or wrong-table field');deps.add(i);return fields[i][1]
  def walk(n):
   k=n[0]
   if k=='field':field(n[1],t)
   elif k=='unary':walk(n[2])
   elif k=='bin':walk(n[2]);walk(n[3])
   elif k=='call':
    v,args=n[1:]
    if v=='LOOKUP':
     r,z=args;require(r[0]=='field','lookup reference required');rf=field(r[1],t);require(rf['type']=='relation' and rf.get('target') in tables,'lookup target');field(literal(z),tables[rf['target']])
    elif v in AGG:
     tid=literal(args[0]);require(tid in tables,'aggregation table missing');target=tables[tid];offset=1 if v=='COUNT' else 2
     if v!='COUNT':field(literal(args[1]),target)
     if len(args)>offset:
      ff=field(literal(args[offset]),target);require(ff['type']=='relation' and ff.get('target')==t['id'],'aggregation filter')
    else:
     for a in args:walk(a)
  walk(parse(f.get('expression')))
 seen=set();active=set()
 def visit(i,depth=0):
  require(i not in active,'cyclic dependency');require(depth<=100,'dependency limit')
  if i in seen or i not in edges:return
  active.add(i)
  for j in edges[i]:visit(j,depth+1)
  active.remove(i);seen.add(i)
 for i in edges:visit(i)
