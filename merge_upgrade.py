"""Merges the BriefFork upgrade into static/index.html.
Run from the project root:
  python merge_upgrade.py              -> CSS + JS
  python merge_upgrade.py --css-only   -> CSS only (for testing)
  python merge_upgrade.py --restore    -> put your original file back
The original is kept in static/index.backup.html and every run starts from it."""
from pathlib import Path
import shutil, sys

root = Path(__file__).parent
html_path = root / "static" / "index.html"
backup = html_path.with_name("index.backup.html")
args = set(sys.argv[1:])

if "--restore" in args:
    if not backup.exists():
        sys.exit("No backup found.")
    shutil.copy(backup, html_path)
    sys.exit("Restored your original static/index.html")

css = (root / "brieffork-upgrade.css").read_text(encoding="utf-8")
js = (root / "brieffork-upgrade.js").read_text(encoding="utf-8")

html = html_path.read_text(encoding="utf-8")
if "BriefFork v3 upgrade" in html:
    if not backup.exists():
        sys.exit("Already merged and no backup found.")
    html = backup.read_text(encoding="utf-8")
else:
    shutil.copy(html_path, backup)

if "</style>" not in html or "</body>" not in html:
    sys.exit("Could not find </style> or </body> in static/index.html.")

FIXES = [('conflict${conflictCount === 1 ? "" : "s"} need a decision', 'conflict${conflictCount === 1 ? " needs" : "s need"} a decision')]
for old, new in FIXES:
    if html.count(old) == 1:
        html = html.replace(old, new)

i = html.rindex("</style>")
html = html[:i] + "\n" + css + "\n" + html[i:]
if "--css-only" not in args:
    j = html.rindex("</body>")
    html = html[:j] + "<script>\n/* BriefFork v3 upgrade */\n" + js + "\n</script>\n" + html[j:]
html_path.write_text(html, encoding="utf-8")
print("Done:", "CSS only" if "--css-only" in args else "CSS + JS", "(original kept in static/index.backup.html)")