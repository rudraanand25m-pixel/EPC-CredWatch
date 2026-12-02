from pathlib import Path
import re
import subprocess
import tempfile

html = Path("static/index.html").read_text(encoding="utf-8")
match = re.search(r"<script>([\s\S]*?)</script>", html)
if not match:
    raise SystemExit("No inline dashboard script found.")
with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as handle:
    handle.write(match.group(1))
    path = handle.name
try:
    subprocess.run(["node", "--check", path], check=True)
finally:
    Path(path).unlink(missing_ok=True)
print("Dashboard JavaScript syntax check passed.")
