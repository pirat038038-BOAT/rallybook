"""Check syntax of inline scripts in volleyball pages using Node."""
from html.parser import HTMLParser
from pathlib import Path
import subprocess
import tempfile

class Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active=False
        self.chunks=[]
    def handle_starttag(self,tag,attrs):
        if tag=="script":
            a=dict(attrs)
            self.active="src" not in a and a.get("type","text/javascript") in ("text/javascript","application/javascript","module")
            if self.active: self.chunks.append([])
    def handle_endtag(self,tag):
        if tag=="script": self.active=False
    def handle_data(self,data):
        if self.active: self.chunks[-1].append(data)

def main():
    pages=sorted(Path("dist/volleyball").glob("*.html"))
    if not pages: raise RuntimeError("No volleyball pages")
    with tempfile.TemporaryDirectory() as d:
        for p in pages:
            parser=Scripts()
            parser.feed(p.read_text(encoding="utf-8"))
            for i,script in enumerate(parser.chunks):
                f=Path(d)/"inline.mjs"
                f.write_text("".join(script),encoding="utf-8")
                subprocess.run(["node","--check",str(f)],check=True)
                print(f"{p}: script {i+1} OK")
if __name__=="__main__": main()
