"""Optional disposable secure-origin test. Requires Playwright/Chromium. Does not use any existing data."""
import functools,http.server,os,pathlib,shutil,threading
from playwright.sync_api import sync_playwright
root=pathlib.Path(__file__).parent
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(http.server.SimpleHTTPRequestHandler,directory=str(root)))
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_port}/FORGE_Studio_1.0.html';password='Disposable document password 24'
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get('FORGE_CHROMIUM') or shutil.which('chromium'),args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page();p.set_default_timeout(12000);p.goto(url);p.wait_for_function('!!repo && forgeStore.primary && forgeStore.pending===0');p.locator('[data-act="documents"]').click();p.locator('[data-act="docunlock"]').click();p.locator('[name=pw]').fill(password);p.locator('[name=create]').check();p.locator('#dialogForm button[type=submit]').click();p.wait_for_function('!!documentVault && !documentBusy');p.locator('[data-act="docnew"]').click();p.locator('[name=title]').fill('Acceptance');p.locator('[name=file]').set_input_files({'name':'test.txt','mimeType':'text/plain','buffer':b'Actual encrypted document'});p.locator('#dialogForm button[type=submit]').click();p.wait_for_function('!documentBusy && docAll().length===1 && forgeStore.pending===0');p.reload();p.wait_for_function('!!repo && forgeStore.primary && forgeStore.pending===0');p.locator('[data-act="documents"]').click();p.locator('[data-act="docunlock"]').click();p.locator('[name=pw]').fill(password);p.locator('#dialogForm button[type=submit]').click();p.wait_for_function('!!documentVault && !documentBusy');assert p.evaluate('async()=>new TextDecoder().decode(await documentVault.get(docAll()[0].versions[0].hash))')=='Actual encrypted document';print('PASS real secure-origin IndexedDB/WebCrypto document vault persistence');b.close()
finally:server.shutdown();server.server_close()
