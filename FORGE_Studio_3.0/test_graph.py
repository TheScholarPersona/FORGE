from pathlib import Path
from playwright.sync_api import sync_playwright
import tempfile,sqlite3
import FORGE_Server as server
html=Path(__file__).with_name('FORGE_Studio_1.0.html').read_text()
pre='<script>const store={};Object.defineProperty(window,"localStorage",{value:{getItem:k=>store[k]??null,setItem:(k,v)=>store[k]=v}})</script>'
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=__import__('os').environ.get('FORGE_CHROMIUM') or __import__('shutil').which('chromium'),args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page(viewport={'width':1440,'height':900});p.set_default_timeout(5000);errors=[];p.on('pageerror',lambda e:errors.append(str(e)));p.set_content(html.replace('<script id="embeddedEngine"',pre+'<script id="embeddedEngine"',1));p.locator('[data-act="graph"]').click();assert p.locator('.graphnode').count()==22
 p.locator('#graphScope').select_option(label='Project Leadership OS');assert p.locator('.graphnode').count()==20;assert p.locator('.graphedge').count()>15;p.locator('[data-act="graphfit"]').click();p.locator('[data-act="graphselect"][data-id="pl:t:projects"]').first.click();assert p.locator('#graphInspector').get_by_role('heading',name='Projekte',exact=True).is_visible();assert not p.locator('#graphInspector [data-act="graphedit"]').count();print('PASS protected leadership graph, 20 tables, fit and inspector')
 p.locator('#graphScope').select_option(label='Projektstudio');assert p.locator('.graphnode').count()==2;p.locator('#graphSearch').fill('Aufgabe');assert p.locator('.graphnode.dim').count()==1;p.locator('#graphSearch').fill('');p.locator('[data-act="graphreset"]').click();node=p.locator('.graphhandle').first;box=node.bounding_box();before=p.locator('.graphnode').first.evaluate('(e)=>e.style.left');p.mouse.move(box['x']+30,box['y']+15);p.mouse.down();p.mouse.move(box['x']+100,box['y']+50,steps=5);p.mouse.up();assert p.locator('.graphnode').first.evaluate('(e)=>e.style.left')!=before;print('PASS search and dragging')
 p.locator('[data-act="graphconnect"]').click();p.locator('select[name="source"]').select_option(label='Projektstudio / Projekte');p.locator('select[name="target"]').select_option(label='Projektstudio / Aufgaben');p.locator('input[name="name"]').fill('Referenztest');p.get_by_role('button',name='Beziehung speichern').click();assert p.evaluate("S().apps[0].tables[0].fields.some(f=>f.name==='Referenztest'&&f.type==='relation')");assert p.locator('.graphregister').get_by_text('Referenztest',exact=False).count()==1
 snapshot=p.evaluate('S()');server.validate(snapshot)
 with tempfile.TemporaryDirectory() as d:
  with sqlite3.connect(Path(d)/'test.sqlite') as c:
   server.write(c,snapshot);assert server.read(c)==snapshot;assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
 print('PASS new relation and SQLite round-trip')
 p.set_viewport_size({'width':390,'height':844});assert p.locator('.graphviewport').is_visible();assert not errors,errors;print('PASS mobile graph, no uncaught JS errors');b.close()
