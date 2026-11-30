#!/usr/bin/env python3
"""Explicit offline-file bridge for a user-managed loopback Ollama embedding service.
Never installs or downloads models. The operator must choose a locally installed model.
"""
import argparse, hashlib, json, math, os, pathlib, sys, urllib.request

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('Redirects are not allowed')

def vector(v):
    return isinstance(v,list) and 2<=len(v)<=1536 and all(type(x) in (int,float) and -1e6<=x<=1e6 and math.isfinite(x) for x in v) and any(x!=0 for x in v)

def embed(text,model,port):
    if not 1<=port<=65535 or not 1<=len(model)<=100 or not model.strip() or 'cloud' in model.lower():
        raise ValueError('Choose a locally installed non-cloud embedding model and valid port')
    if not isinstance(text,str) or not 0<len(text)<=100151:raise ValueError('Empty/oversized text')
    req=urllib.request.Request(f'http://127.0.0.1:{port}/api/embed',data=json.dumps({'model':model,'input':text,'truncate':False},ensure_ascii=False).encode(),headers={'Content-Type':'application/json'},method='POST')
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open(req,timeout=120) as r:raw=r.read(2_000_001)
    if len(raw)>2_000_000:raise ValueError('Oversized model response')
    result=json.loads(raw);values=result.get('embeddings')
    if not isinstance(values,list) or len(values)!=1 or not vector(values[0]):raise ValueError('Invalid model response/dimension')
    return values[0]

def build_request(request,model,port):
    if not isinstance(request,dict) or request.get('format')!='forge-embedding-request' or request.get('version')!=1 or not isinstance(request.get('sources'),list) or not 1<=len(request['sources'])<=25:raise ValueError('Invalid FORGE embedding request')
    checked=[];seen=set()
    for s in request['sources']:
        if not isinstance(s,dict) or set(s)!={'source','digest','text'} or not isinstance(s['source'],str) or not 1<=len(s['source'])<=210 or s['source'] in seen or not isinstance(s['text'],str) or not 0<len(s['text'])<=100151 or hashlib.sha256(s['text'].encode('utf-8')).hexdigest()!=s['digest']:raise ValueError('Invalid or changed source')
        checked.append(s);seen.add(s['source'])
    results=[];dim=None
    for s in checked:
        v=embed(s['text'],model,port)
        if dim is not None and len(v)!=dim:raise ValueError('Provider changed vector dimensions')
        dim=len(v);results.append({'source':s['source'],'digest':s['digest'],'values':v})
    return {'model':model,'embeddings':results}

def read_limited(path,limit):
    with open(path,'rb') as f:raw=f.read(limit+1)
    if len(raw)>limit:raise ValueError('Input too large')
    return raw.decode('utf-8')

def write_new(path,data):
    raw=json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2).encode('utf-8')
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    except BaseException:
        pathlib.Path(path).unlink(missing_ok=True);raise

def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group(required=True);g.add_argument('--request');g.add_argument('--query-file');p.add_argument('--model',required=True);p.add_argument('--port',type=int,default=11434);p.add_argument('--output',required=True);a=p.parse_args()
    try:
        if pathlib.Path(a.output).exists():raise ValueError('Output already exists')
        if a.request:out=build_request(json.loads(read_limited(a.request,16_000_000)),a.model,a.port)
        else:out={'model':a.model,'values':embed(read_limited(a.query_file,400_000),a.model,a.port)}
        write_new(a.output,out);print('Embedding JSON saved. Import it explicitly in FORGE Mind.')
    except Exception as e:
        # Do not include response bodies or source text in errors.
        print('Embedding failed: '+type(e).__name__,file=sys.stderr);return 1
    return 0
if __name__=='__main__':sys.exit(main())
