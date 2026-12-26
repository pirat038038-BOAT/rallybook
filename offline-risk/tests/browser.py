"""Chromium audit. Work on a temporary database only."""
import os, sys, json, tempfile, threading, contextlib, functools, argparse
from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect
BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))
FILES=json.loads((BASE/'assets.json').read_text())
PAGES=[s for s in FILES if s.endswith('.html')]

@contextlib.contextmanager
def serve(snapshot=None):
    with tempfile.TemporaryDirectory() as tmp:
        if snapshot:
            class Original(SimpleHTTPRequestHandler):
                def log_message(self,*args): pass
            server=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Original,directory=str(snapshot)))
        else:
            import studio_server
            server=studio_server.create(0,Path(tmp))
        with server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try: yield 'http://127.0.0.1:'+str(server.server_port)
            finally: server.shutdown();thread.join(5)

def smoke(host,ctx,before):
    p=ctx.new_page()
    errors=[]; outside=[]; missing=set(); wide=[]
    p.on("pageerror",lambda e:errors.append(str(e)[:170]))
    p.on("response",lambda res:errors.append((res.status,res.url)) if res.status>=400 else None)
    for page in PAGES+([] if before else ['dashboard.html']):
        p.set_viewport_size({'width':1380,'height':860})
        assert p.goto(host+'/'+page).status==200
        p.wait_for_load_state('networkidle')
        links=p.locator('a[href]').evaluate_all('els=>els.map(x=>x.href)')
        missing.update(urlsplit(u).path for u in links if u.startswith(host) and urlsplit(u).path.strip('/') not in FILES+['dashboard.html','local/backup',''])
        outside.extend(u for u in links if not u.startswith(host) and not u.startswith('http://127.0.0.1:8764/'))
        if not before:
            expect(p.locator('#rbSidebar')).to_be_visible()
            assert p.locator('#rbSidebar details').count()==10
        for w in [1380,390]:
            p.set_viewport_size({'width':w,'height':860})
            width=p.evaluate('document.documentElement.scrollWidth')
            if width>w: wide.append((page,w,width))
        print('PAGE',page,'headings',p.locator('h1').count(),'forms',p.locator('form').count(),flush=True)
    print('Missing navigation',sorted(missing),'non-module links',len(outside),'overflows',wide,'errors',errors,flush=True)
    if not before: assert not (missing or outside or wide or errors)
    p.set_viewport_size({'width':1400,'height':860})
    p.goto(host+'/capital-multi-portfolio.html')
    if not before:expect(p.locator('#rbStorage')).to_be_visible()
    p.fill('#a_id','AC-UAT');p.fill('#a_name','Synthetic Account');p.fill('#a_initial','1200.25')
    p.click('#accountForm button[type=submit]')
    expect(p.locator('#accountRows')).to_contain_text('AC-UAT')
    p.wait_for_timeout(1100)
    p.reload();p.wait_for_load_state('networkidle')
    keep='AC-UAT' in p.locator('#accountRows').inner_text()
    print('Saved account survives reload:',keep,flush=True)
    if not before:assert keep
    if not before:
        p.goto(host+'/dashboard.html')
        expect(p.locator('#rbTotal')).to_have_text('1,200.25')
        if os.environ.get('RB_SHOTS'):
            p.screenshot(path=str(Path(os.environ['RB_SHOTS'])/'Rallybook-Studio65-Dashboard.png'))
        with p.expect_download() as event:
            p.locator('#rbBackupPanel [download]').click()
        import sqlite3
        with contextlib.closing(sqlite3.connect(event.value.path())) as db:
            assert db.execute("PRAGMA integrity_check").fetchone()[0]=='ok'
            assert db.execute("SELECT COUNT(*) FROM snapshots WHERE name='portfolio'").fetchone()[0]==1
        p.set_viewport_size({'width':390,'height':844})
        p.focus('#rbMenu')
        p.keyboard.press('Enter')
        expect(p.locator('#rbSidebar')).to_be_visible()
        p.fill('#rbFind','กระทบยอด')
        expect(p.locator('#rbLinks a:visible')).to_have_count(1)
        p.keyboard.press('Escape')
        expect(p.locator('#rbSidebar')).to_be_hidden()
        print('PASS backup integrity, THB dashboard, keyboard and mobile search')
    p.close()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--snapshot',type=Path)
    args=parser.parse_args()
    with serve(args.snapshot) as host, sync_playwright() as pw:
        br=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
        ctx=br.new_context(accept_downloads=True);ctx.set_default_timeout(7000)
        external=[]
        def fence(route):
            if route.request.url.startswith(host+'/'):route.continue_()
            else:external.append(urlsplit(route.request.url).hostname);route.abort()
        ctx.route('**/*',fence)
        smoke(host,ctx,bool(args.snapshot))
        assert not external,external
        print('No external requests')
        br.close()
if __name__=='__main__':main()
