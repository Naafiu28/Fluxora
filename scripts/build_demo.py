"""Build the public demo: the same web app, with the API running inside the browser (web/demo.js).

python scripts/build_demo.py [output folder, default _site]
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "_site")
shutil.rmtree(out, ignore_errors=True)
shutil.copytree(ROOT / "web", out)
shutil.copy(ROOT / "fluxora" / "demo_data.json", out)
page = out / "index.html"
html = page.read_text(encoding="utf-8")
switch = '<meta name="fluxora-backend" content="browser">'
page.write_text(html.replace("<title>", f"{switch}\n  <title>", 1), encoding="utf-8")
assert switch in page.read_text(encoding="utf-8")
print(f"Demo written to {out}")
