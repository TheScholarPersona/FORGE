"""Dashboard UI integration and metadata persistence; Chromium with simulated storage."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import tempfile,sqlite3,copy
import FORGE_Server as server
html=Path(__file__).with_name('FORGE_Studio_1.0.html').read_text()
pre='<script>const store={};Object.defineProperty(window,"localStorage",{value:{getItem:k=>store[k]??null,setItem:(k,v)=>store[k]=v}})</script>'
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=__import__('os').environ.get('FORGE_CHROMIUM') or __import__('shutil').which('chromium'),args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page(viewport={'width':1440,'height':1000});p.set_default_timeout(4000);errors=[];p.on('pageerror',lambda e:errors.append(str(e)));p.set_content(html.replace('<script id="embeddedEngine"',pre+'<script id="embeddedEngine"',1));p.locator('[data-act="dashboards"]').first.click();p.locator('[data-act="dashsample"]').click();assert p.locator('.dash-card').count()>=7
 print('Sample widgets',p.locator('.dash-widget-body').all_inner_texts());assert not p.get_by_text('Widget konnte nicht angezeigt werden:',exact=False).count();assert p.locator('.dash-chart').count()==2;assert p.locator('.dash-pie').count()==1;assert p.locator('.dash-kpi').count()==3
 p.screenshot(path='test-dashboard.png');p.locator('#dashQuery').fill('Website Relaunch');assert p.locator('.dash-kpi').first.inner_text()=='1';p.locator('[data-act="dashclear"]').click();assert p.locator('.dash-kpi').first.inner_text()!='1';print('PASS sample, live KPI, all charts, embedded table, global search')
 p.locator('[data-act="dashtoggle"]').click();first=p.evaluate('dashCurrent().widgets[0].id');p.locator('[data-act="dashdown"]').first.click();assert p.evaluate('dashCurrent().widgets[1].id')==first
 heads=p.locator('.dash-card-head');moved=p.evaluate('dashCurrent().widgets[0].id');heads.first.drag_to(heads.nth(2));assert p.evaluate('dashCurrent().widgets[2].id')==moved;print('PASS native layout drag-and-drop');p.locator('[data-act="dashsettings"]').click();p.locator('input[name="name"]').fill('Executive Dashboard');p.locator('select[name="filterField"]').select_option(label='Projektstudio / Projekte / Status');p.locator('#dialogForm button[type=submit]').click();assert p.locator('.dash-heading h1').inner_text()=='Executive Dashboard';p.locator('#dashFilter').fill('In Arbeit');assert all(x=='1' or '2.400' in x for x in p.locator('.dash-kpi').all_inner_texts());p.locator('[data-act="dashsavefilters"]').click();assert p.evaluate('dashCurrent().filterValue')=='In Arbeit';p.locator('[data-act="dashclear"]').click();print('PASS field filter and saved defaults')
 p.locator('[data-act="dashadd"]').click();p.locator('#dashKind').select_option('text');p.locator('input[name="name"]').fill('Hinweise');p.locator('textarea[name="text"]').fill('Testnotiz');p.locator('#dialogForm button[type=submit]').click();assert p.get_by_text('Testnotiz',exact=True).is_visible();print('PASS reorder, page settings, new widget')
 p.locator('[data-act="dashtoggle"]').click();p.locator('[data-act="dashform"]').click();form=p.locator('[data-dash-form]');assert form.count();tid=p.evaluate('dashCurrent().widgets.find(w=>w.kind==="form").tableId');f=p.evaluate('getT(S(),'+repr(tid)+').fields[0].id');form.locator('[name="v_'+f+'"]').fill('Neues Dashboard Projekt');print('Form fields',form.locator('input,select').count());form.locator('button[type=submit]').click();assert p.evaluate('getT(S(),'+repr(tid)+').records.some(r=>Object.values(r.values).includes("Neues Dashboard Projekt"))');assert not p.locator('[data-dash-form]').count();print('PASS inline form writes common repository')
 snap=p.evaluate('S()');server.validate(snap)
 with tempfile.TemporaryDirectory() as d:
  with sqlite3.connect(Path(d)/'test.sqlite') as db:
   server.write(db,snap);assert server.read(db)==snap;assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
 bad=copy.deepcopy(snap);bad['dashboards'][0]['widgets'][0]['width']=99
 try:server.validate(bad)
 except (AssertionError,ValueError):pass
 else:raise AssertionError('invalid widget accepted')
 assert p.evaluate('''()=>{const base=structuredClone(S()),l=structuredClone(base),r=structuredClone(base);l.dashboards[0].name='Umbenannt';r.apps[0].tables[0].records[0].values[r.apps[0].tables[0].fields[0].id]='Remote';const z=mergeWorkspace(base,l,r);return !z.conflicts.length&&z.merged.dashboards[0].name==='Umbenannt'&&Object.values(z.merged.apps[0].tables[0].records[0].values).includes('Remote')}''')
 p.evaluate('repo.state=validateSnapshot(JSON.parse(store[JSON_KEY]));render()');assert p.locator('.dash-heading h1').inner_text()=='Executive Dashboard';p.set_viewport_size({'width':390,'height':844});assert p.locator('.dash-card').first.is_visible();assert not errors,errors;print('PASS SQLite round trip, invalid metadata rejected, merge, local reload, mobile');b.close()
