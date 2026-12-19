"""Consistency fixes that run after verifier.py. Pure Python, no model calls, nothing stored.

Fixes three problems seen in multi-turn use:
1. A Missing/Unclear claim stays on screen after a later reply settled it.
2. The same unresolved conflict is written to the change log again on every reply.
3. The deliverables checklist lists the same evidence twice.
"""
import re

CAT_TO_FIELD = {
    "goal": "Goal",
    "audience": "Audience",
    "deliverables": "Deliverables",
    "platform": "Platform and tech",
    "timeline": "Timeline",
    "budget": "Budget",
    "design": "Design and content",
    "success": "Success criteria",
}  # "scope" is left out on purpose: it maps to two brief fields, so it is never pruned.


def _norm(text):
    t = re.sub(r"[^a-z0-9\s]", " ", str(text or "").lower())
    t = re.sub(r"\band\b", " ", t)
    return " ".join(t.split())


def _dicts(items):
    return [x for x in items if isinstance(x, dict)] if isinstance(items, list) else []


def _settled_fields(brief):
    """Brief fields that are really confirmed (a field held for a conflict is not settled)."""
    return {
        b.get("field")
        for b in _dicts(brief)
        if b.get("status") == "confirmed"
        and not b.get("pending_conflict")
        and (b.get("value") or "").strip() not in ("", "To be confirmed")
    }


def reconcile_claims(claims, brief):
    """Drop claims a later reply has made stale.

    - Missing: dropped once the matching brief field is confirmed (and not in conflict).
    - Unclear: dropped only when a Confirmed claim in the same category quotes a longer,
      more specific version of it ("next quarter" -> "Early next quarter").
    Vague wording that is still vague (e.g. "modern") is kept.
    """
    claims = _dicts(claims)
    settled = _settled_fields(brief)
    confirmed = {}
    for c in claims:
        if c.get("label") == "confirmed" and c.get("quote"):
            confirmed.setdefault((c.get("category") or "").lower(), []).append(_norm(c["quote"]))
    out = []
    for c in claims:
        cat = (c.get("category") or "").lower()
        if c.get("label") == "missing" and CAT_TO_FIELD.get(cat) in settled:
            continue
        if c.get("label") == "unclear":
            q = _norm(c.get("quote"))
            if q and any(q != o and q in o for o in confirmed.get(cat, [])):
                continue
        out.append(c)
    return out


def drop_repeated_conflicts(change_log, previous_brief):
    """Do not log a conflict again when the previous brief already held it for the same new value."""
    pending = {
        b.get("field"): _norm(b.get("proposed_value"))
        for b in _dicts(previous_brief)
        if b.get("pending_conflict") and b.get("field")
    }
    out = []
    for c in _dicts(change_log):
        if (
            c.get("kind") in ("contradiction", "scope_change")
            and pending.get(c.get("field"))
            and _norm(c.get("after")) == pending[c.get("field")]
        ):
            continue
        out.append(c)
    return out


def dedupe_checklist(items):
    """Merge checklist rows that point at the same evidence or say the same thing."""
    out = []
    for it in _dicts(items):
        n, q = _norm(it.get("item")), _norm(it.get("quote"))
        hit = None
        for i, o in enumerate(out):
            on, oq = _norm(o.get("item")), _norm(o.get("quote"))
            if (n and on and (n == on or n in on or on in n)) or (q and oq and q == oq):
                hit = i
                break
        if hit is None:
            out.append(it)
        elif it.get("status") == out[hit].get("status") and len(n) > len(_norm(out[hit].get("item"))):
            out[hit] = it  # keep the fuller wording
    return out