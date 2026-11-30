"""Acceptance runner with explicit PASS/FAIL/NOT RUN. Optional tests use disposable data."""
import argparse,json,pathlib,platform,subprocess,sys,shutil,datetime,importlib.util
ROOT=pathlib.Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('--real-browser',action='store_true');p.add_argument('--apple-build',action='store_true');p.add_argument('--ollama',action='store_true',help='Requires separately configured local Ollama; see START_2.6.md');p.add_argument('--sqlcipher',action='store_true');p.add_argument('--report',default='ACCEPTANCE_RESULT.json');a=p.parse_args()
rows=[]
def run(name,cmd,selected=True,prereq=True):
 if not selected or not prereq:status='NOT RUN';code=None
 else:
  try:code=subprocess.run(cmd,cwd=ROOT,timeout=900).returncode;status='PASS' if code==0 else 'FAIL'
  except (OSError,subprocess.TimeoutExpired):code=None;status='FAIL'
 rows.append({'suite':name,'status':status,'exitCode':code});print(name,status,flush=True)
run('web/server regression suites',[sys.executable,'run_tests.py'])
run('Nexus core search and cockpit',['node','test_nexus.js'])
run('Nexus prepared search and embedded parity',['node','test_nexus_search.js'])
run('25k records / 1k notes hardened HTTP two-client sync',[sys.executable,'test_capacity.py','--http'])
run('Nexus UI and mobile',[sys.executable,'test_nexus_ui.py'])
for f in ('storage','server','ui'):run('hardening '+f,[sys.executable,'test_hardening_'+f+'.py'])
run('5 Swift core/bridge suites (chunk storage, recovery and file export)',[sys.executable,'AppleRuntime/Tests/run_native_tests.py'],prereq=bool(shutil.which('swiftc')))
for f in ('primary','vault','documents'):run('real browser '+f,[sys.executable,'test_'+f+'_real_browser.py'],a.real_browser)
run('real browser 25k capacity / actual IndexedDB',['node','test_capacity_real_browser.js','--report','BROWSER_CAPACITY_RESULT.json'],a.real_browser)
run('hardened server real browser / conflicts / offline cold start',['node','test_server_real_browser.js','--report','SERVER_BROWSER_RESULT.json'],a.real_browser)
run('SQLCipher actual runtime',[sys.executable,'test_sqlcipher_acceptance.py'],a.sqlcipher,importlib.util.find_spec('sqlcipher3') is not None)
run('Apple SDK build',['bash','AppleRuntime/Tests/check_apple_build.sh'],a.apple_build,platform.system()=='Darwin' and bool(shutil.which('xcodebuild')))
run('Real Ollama',[sys.executable,'test_intelligence_real_ollama.py'],a.ollama)
for n in ('Safari/iOS/iPadOS device acceptance','Real Node-RED configured flow','Safari/iOS installed PWA offline cold start','Independent security review','Encrypted volume recovery'):
 rows.append({'suite':n,'status':'MANUAL / NOT RUN','exitCode':None})
report={'release':'3.0','generated':datetime.datetime.now(datetime.timezone.utc).isoformat(),'platform':platform.system(),'results':rows}
pathlib.Path(a.report).write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2));sys.exit(any(r['status']=='FAIL' for r in rows))
