"""Patches app.py to use reconcile.py and to reject malformed JSON safely.
Run from the project root:  python apply_round3_fixes.py
All-or-nothing: if any expected line is not found exactly once, nothing is changed.
A backup is saved as app.py.bak."""
from pathlib import Path
import shutil, sys

path = Path(__file__).parent / "app.py"
src = path.read_text(encoding="utf-8")

EDITS = [
("import reconcile",
 'from review import ReviewError, analyze_review, analyze_update  # noqa: E402\n',
 'from review import ReviewError, analyze_review, analyze_update  # noqa: E402\n'
 'from reconcile import dedupe_checklist, drop_repeated_conflicts, reconcile_claims  # noqa: E402\n'),

("checklist in /review",
 '    result = verify_analysis(raw, text)\n',
 '    result = verify_analysis(raw, text)\n'
 '    result["checklist"] = dedupe_checklist(result.get("checklist"))\n'),

("safe input in /review",
 '    data = request.get_json(silent=True) or {}\n'
 '    text = (data.get("text") or "").strip()\n',
 '    data = request.get_json(silent=True)\n'
 '    data = data if isinstance(data, dict) else {}\n'
 '    text = data.get("text")\n'
 '    text = text.strip() if isinstance(text, str) else ""\n'),

("safe input in /update",
 '    data = request.get_json(silent=True) or {}\n'
 '    source = (data.get("source_text") or data.get("original") or "").strip()\n'
 '    reply = (data.get("reply") or "").strip()\n'
 '    previous_brief = data.get("previous_brief") or []\n'
 '    previous_claims = data.get("previous_claims") or []\n'
 '    previous_alerts = data.get("previous_alerts") or []\n',
 '    data = request.get_json(silent=True)\n'
 '    data = data if isinstance(data, dict) else {}\n'
 '\n'
 '    def _s(v):\n'
 '        return v.strip() if isinstance(v, str) else ""\n'
 '\n'
 '    def _l(v):\n'
 '        return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []\n'
 '\n'
 '    source = _s(data.get("source_text") or data.get("original"))\n'
 '    reply = _s(data.get("reply"))\n'
 '    previous_brief = _l(data.get("previous_brief"))\n'
 '    previous_claims = _l(data.get("previous_claims"))\n'
 '    previous_alerts = _l(data.get("previous_alerts"))\n'),

("no repeated conflicts in change log",
 '    change_log = diff_briefs(previous_brief, result["brief"])\n',
 '    change_log = diff_briefs(previous_brief, result["brief"])\n'
 '    change_log = drop_repeated_conflicts(change_log, previous_brief)\n'),

("drop stale claims",
 '    result["brief"], result["alerts"] = hold_contradicted_fields(\n'
 '        previous_brief, result["brief"], alerts\n'
 '    )\n',
 '    result["brief"], result["alerts"] = hold_contradicted_fields(\n'
 '        previous_brief, result["brief"], alerts\n'
 '    )\n'
 '    result["claims"] = reconcile_claims(result["claims"], result["brief"])\n'),

("checklist in /update",
 '    result["checklist"] = build_checklist(result["brief"], result["claims"])\n',
 '    result["checklist"] = dedupe_checklist(build_checklist(result["brief"], result["claims"]))\n'),
]

if "reconcile_claims" in src:
    sys.exit("app.py already patched. Nothing to do.")
bad = [name for name, old, _ in EDITS if src.count(old) != 1]
if bad:
    sys.exit("Not changed. Could not find these lines exactly once: " + ", ".join(bad) +
             "\nSend me your app.py and I will adjust the patch.")
for _, old, new in EDITS:
    src = src.replace(old, new)
shutil.copy(path, path.with_name("app.py.bak"))
path.write_text(src, encoding="utf-8")
print("Patched app.py (%d edits). Backup: app.py.bak" % len(EDITS))