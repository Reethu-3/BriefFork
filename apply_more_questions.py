"""Makes the first analysis ask one question per important gap (4 to 8), so the counter
can show the real total from the start (for example 0 of 7).
Run from the project root:  python apply_more_questions.py
All-or-nothing. Backup saved as review.py.bak. Undo: copy review.py.bak over review.py."""
from pathlib import Path
import shutil, sys

path = Path(__file__).parent / "review.py"
src = path.read_text(encoding="utf-8")
EDITS = [
    ("question count in the prompt",
     "questions: 4, most important first",
     "questions: one for each important gap, at least 4 and at most 8, most important first"),
    ("token limit for the first analysis",
     r'return _call(REVIEW_SYSTEM, "CLIENT TEXT:\n\n" + text, 2400)',
     r'return _call(REVIEW_SYSTEM, "CLIENT TEXT:\n\n" + text, 3400)'),
]
if "at least 4 and at most 8" in src:
    sys.exit("review.py already patched. Nothing to do.")
bad = [n for n, old, _ in EDITS if src.count(old) != 1]
if bad:
    sys.exit("Not changed. Could not find exactly once: " + ", ".join(bad))
for _, old, new in EDITS:
    src = src.replace(old, new)
shutil.copy(path, path.with_name("review.py.bak"))
path.write_text(src, encoding="utf-8")
print("Patched review.py (%d edits). Backup: review.py.bak" % len(EDITS))