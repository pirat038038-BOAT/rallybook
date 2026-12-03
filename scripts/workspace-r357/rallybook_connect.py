"""R3.57 public-to-local page navigation. Account, session and storage stay with R3.57."""
from html import escape
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

HOME = 'https://rallybook-wta-th.primebead25.chatgpt.site'
DESTINATIONS = {
    'login': ('Login กลาง', '/workspace/timeline#memberPanel'),
    'integrated': ('Integrated System', '/workspace/timeline#dashSection'),
    'personal-finance': ('การเงินส่วนตัว', '/workspace/personal-finance'),
    'scenarios': ('คลังและเปรียบเทียบแผนระยะยาว', '/workspace/personal-finance#studio-long-term-expense'),
    'project-finance': ('การเงินโครงการ', '/workspace/finance'),
    'timeline': ('Project Timeline', '/workspace/timeline#ganttSection'),
    'research': ('Sports Research', '/workspace/research'),
}


def install(workspace):
    if workspace.RELEASE != 'R3.57':
        raise RuntimeError('This connector requires Rallybook R3.57.')
    original_handler = workspace.handler
    original_mount = workspace.mount_html

    def mount(html, view):
        page = original_mount(html, view)
        # Replace only the navigation inserted by the R3.57 adapter.
        prefix = '<nav aria-label="Rallybook systems"'
        start = page.find(prefix)
        if start == -1:
            return page
        end = page.index('</nav>', start) + len('</nav>')
        links = [f'<a href="{HOME}/rallybook-systems.html">ศูนย์รวม Rallybook</a>']
        links.extend(f'<a href="{path}">{escape(label)}</a>' for label, path in DESTINATIONS.values())
        nav = '<nav aria-label="ระบบ Rallybook" style="display:flex;flex-wrap:wrap;gap:1rem;padding:1rem;background:#eef5ed">' + ''.join(links) + '</nav>'
        return page[:start] + nav + page[end:]

    def handler(accounts, port, origin, secure):
        parent = original_handler(accounts, port, origin, secure)
        class WithEntry(parent):
            def route(self, post):
                key = self.path.removeprefix('/workspace/enter/')
                if post or self.command != 'GET' or key == self.path or key not in DESTINATIONS:
                    return super().route(post)
                if (self.headers.get('Host') != urlsplit(origin).netloc
                        or self.headers.get('Sec-Fetch-Mode') not in (None, 'navigate')
                        or self.headers.get('Sec-Fetch-Dest') not in (None, 'document')):
                    return self.reply(403, {'error': 'Page navigation required'})
                # Public landing only. The next click is same-origin and uses stock auth.
                label, path = DESTINATIONS[key]
                body = f'''<!doctype html><html lang="th"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{label} · Rallybook</title><style>body{{font:1.05rem/1.7 system-ui;color:#183c32;margin:12vh auto;padding:1.2rem;max-width:32rem}}a{{color:#07583e}}.open{{display:inline-block;padding:.65rem 1.1rem;background:#154d3d;color:white;border-radius:.5rem}}</style><main><small>Rallybook · พื้นที่ส่วนตัว R3.57</small><h1>{label}</h1><p>กำลังเปิดระบบบนเครื่องนี้ หากยังไม่ได้เข้าสู่ระบบ จะพบหน้า Login กลาง</p><p><a class="open" href="{path}">เข้าสู่{label if key != 'login' else 'ระบบสมาชิก'}</a></p><a href="{HOME}/rallybook-systems.html">กลับศูนย์รวม Rallybook</a></main></html>'''.encode()
                # Serve a constant landing with no cookies, private data or API calls.
                self.send_response(200)
                for name, value in {
                    'Content-Type':'text/html; charset=utf-8', 'Content-Length':str(len(body)),
                    'Cache-Control':'no-store', 'Referrer-Policy':'no-referrer',
                    'X-Content-Type-Options':'nosniff', 'X-Frame-Options':'DENY',
                    'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
                }.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)
        return WithEntry

    workspace.mount_html = mount
    workspace.handler = handler


if __name__ == '__main__':
    app = Path(__file__).resolve().parent / 'legacy_app'
    if not (app / 'workspace_server.py').is_file():
        sys.exit('Place the connector beside START_R357.cmd.')
    sys.path.insert(0, str(app))
    os.chdir(app)
    import workspace_server
    install(workspace_server)
    workspace_server.main()
