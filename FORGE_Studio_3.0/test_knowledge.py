from pathlib import Path
from playwright.sync_api import sync_playwright
import os,shutil
html=Path(__file__).with_name('FORGE_Studio_1.0.html').read_text()
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.environ.get('FORGE_CHROMIUM') or shutil.which('chromium'),args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page(accept_downloads=True,viewport={'width':1360,'height':900});errs=[];p.on('pageerror',lambda e:errs.append(str(e)))
 # Isolated Chromium page with simulated localStorage. IndexedDB may be denied on opaque origin.
 p.set_content(html.replace('<script id="embeddedEngine"','<script>const store={};Object.defineProperty(window,"localStorage",{value:{getItem:k=>store[k]??null,setItem:(k,v)=>store[k]=v}})</script><script id="embeddedEngine"',1));p.locator('[data-act="knowledge"]').click();p.locator('#knowQuery').fill('Website Relaunch');p.locator('[data-act="knowsearch"]').click();assert p.locator('[data-know-id]').count()>0;p.locator('[data-know-id]').first.check();p.locator('[data-act="knowhandover"]').click();assert 'Website Relaunch' in p.locator('#knowMD').input_value();p.locator('#dialogForm button[type=submit]').click();p.locator('[data-act="knowsave"]').click();p.locator('#knowArchive').filter(has_text='').wait_for();p.wait_for_function("document.querySelector('#knowArchive').textContent.length>0");print('IndexedDB status:',p.locator('#knowArchive').inner_text());p.screenshot(path='knowledge-screenshot.png');assert not errs,errs;print('PASS knowledge search, selection, Markdown, IndexedDB status/error path');b.close()
