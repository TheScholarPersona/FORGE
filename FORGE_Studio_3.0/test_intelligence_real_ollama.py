"""Optional manual acceptance test. Uses only synthetic inputs; requires explicitly prepared offline Ollama."""
import argparse, os
import intelligence_gateway as ai
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--chat-model',required=True);p.add_argument('--embedding-model',required=True);p.add_argument('--port',type=int,default=11434);p.add_argument('--confirm-offline',action='store_true');a=p.parse_args()
if not a.confirm_offline:p.error('First verify Ollama local-only configuration, then pass --confirm-offline')
os.environ.update(FORGE_AI_ENABLE='1',FORGE_AI_CHAT_MODELS=a.chat_model,FORGE_AI_EMBED_MODELS=a.embedding_model,FORGE_AI_PORT=str(a.port))
r=ai.run({'operation':'chat','model':a.chat_model,'mode':'chat','question':'Welche Farbe hat das Testobjekt?','sources':[{'label':'S1','ref':'wiki:synthetic','title':'Test','excerpt':'Das Testobjekt ist blau.'}]});print('Model answer (synthetic):',r['answer']);print('Known markers:',r['citations'],'Unknown markers:',r['unknownCitations']);v=ai.run({'operation':'embed','model':a.embedding_model,'inputs':['Synthetischer Test']});print('Embedding dimension:',len(v['embeddings'][0]));print('Transport smoke test complete; answer correctness must be checked manually.')
