"""Real loopback HTTP transport with simulated provider; no Ollama runtime."""
import json,hashlib,tempfile,pathlib,threading
from http.server import BaseHTTPRequestHandler,HTTPServer
import forge_embed as f
seen=[]
class H(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_POST(self):
  assert self.path=='/api/embed';x=json.loads(self.rfile.read(int(self.headers['Content-Length'])));seen.append(x)
  if x['input']=='redirect':self.send_response(302);self.send_header('Location','http://example.invalid/');self.end_headers();return
  raw=json.dumps({'embeddings':[[1,0]]}).encode();self.send_response(200);self.end_headers();self.wfile.write(raw)
s=HTTPServer(('127.0.0.1',0),H);t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
try:
 port=s.server_port;text='Private test source';digest=hashlib.sha256(text.encode()).hexdigest();req={'format':'forge-embedding-request','version':1,'sources':[{'source':'wiki:1','digest':digest,'text':text}]}
 out=f.build_request(req,'fixture:local',port);assert out['embeddings'][0]['values']==[1,0];assert seen[0]['truncate'] is False
 try:f.build_request({**req,'sources':[{**req['sources'][0],'digest':'0'*64}]},'fixture:local',port);raise AssertionError('invalid digest accepted')
 except ValueError:pass
 assert len(seen)==1
 try:f.embed('redirect','fixture:local',port);raise AssertionError('redirect accepted')
 except ValueError:pass
 try:f.embed(text,'fixture:cloud',port);raise AssertionError('cloud model accepted')
 except ValueError:pass
 with tempfile.TemporaryDirectory() as tmp:
  p=pathlib.Path(tmp)/'out.json';f.write_new(p,out);assert json.loads(p.read_text())==out
  try:f.write_new(p,out);raise AssertionError('overwritten')
  except FileExistsError:pass
 print('PASS embedding adapter: actual loopback HTTP to mock model, source digest, no truncation, redirect denial, cloud-name guard, exclusive output')
finally:s.shutdown();s.server_close();t.join()
