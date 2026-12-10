from pathlib import Path
import re
import subprocess
import tempfile

html_path = Path(__file__).resolve().parents[2] / "index.html"
html = html_path.read_text(encoding="utf-8")
scripts = re.findall(r"<script\\b([^>]*)>(.*?)</script\\s*>", html, flags=re.IGNORECASE | re.DOTALL)
inline_scripts = [(attrs, body) for attrs, body in scripts if not re.search(r"\\bsrc\\s*=", attrs, flags=re.IGNORECASE)]
if not inline_scripts:
    raise SystemExit("No inline JavaScript blocks were found to validate.")

with tempfile.TemporaryDirectory() as directory:
    for index, (_, body) in enumerate(inline_scripts, start=1):
        script_path = Path(directory) / f"inline-{index}.js"
        script_path.write_text(body, encoding="utf-8")
        result = subprocess.run(["node", "--check", str(script_path)], capture_output=True, text=True)
        if result.returncode:
            print(result.stdout)
            print(result.stderr)
            raise SystemExit(f"Inline JavaScript block {index} failed syntax validation.")

print(f"Validated {len(inline_scripts)} inline JavaScript blocks.")
