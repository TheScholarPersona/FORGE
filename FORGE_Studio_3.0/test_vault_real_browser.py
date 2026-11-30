"""Optional real localhost Chromium / WebCrypto / IndexedDB acceptance test. Disposable browser profile."""
import functools,http.server,os,pathlib,shutil,threading
from playwright.sync_api import sync_playwright
root=pathlib.Path(__file__).parent
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(http.server.SimpleHTTPRequestHandler,directory=str(root)))
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f'http://127.0.0.1:{server.server_port}/FORGE_Studio_1.0.html';password='Disposable test passphrase 22'
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get('FORGE_CHROMIUM') or shutil.which('chromium'),args=['--no-sandbox','--disable-dev-shm-usage']);p=b.new_page();p.set_default_timeout(20000);p.on('dialog',lambda d:d.accept());p.goto(url)
  p.wait_for_function('!!repo && forgeStore.primary && forgeStore.pending===0');p.evaluate("change(s=>s.apps[0].name='Private acceptance value')");p.wait_for_function('forgeStore.pending===0');p.locator('[data-act="settings"]').click();p.locator('[data-act="secenable"]').click();p.locator('#vaultGate').wait_for();p.locator('#vaultPassword').fill(password);p.locator('#vaultRepeat').fill(password);p.locator('#vaultForm button').click();p.wait_for_function('!!repo && !!securityVault && forgeStore.pending===0');assert p.evaluate('S().apps[0].name')=='Private acceptance value'
  assert not p.evaluate('async()=>JSON.stringify(await securityIO.get(JSON_KEY)).includes("Private acceptance value")')
  p.locator('[data-act="seclock"]').first.click();p.locator('#vaultGate').wait_for();p.locator('#vaultPassword').fill('Wrong test password 22');p.locator('#vaultForm button').click();p.get_by_text('Falsches Passwort oder beschädigter lokaler Tresor',exact=False).wait_for();p.locator('#vaultPassword').fill(password);p.locator('#vaultForm button').click();p.wait_for_function('!!repo && !!securityVault && forgeStore.pending===0');assert p.evaluate('S().apps[0].name')=='Private acceptance value';print('PASS REAL Chromium secure-origin IndexedDB migration, authenticated encryption and lock/unlock');b.close()
finally:server.shutdown();server.server_close()
