"""Evidence checks. Nothing is Confirmed unless the client's exact words are in the text."""
import re

from review import FIELDS

_TR = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2013": "-", "\u2014": "-", "\u00a0": " ", "\u200b": "",
})
LABEL_MAP = {"stated": "confirmed", "assumed": "unclear", "conflict": "unclear"}
LABELS = ("confirmed", "unclear", "missing")
CHECKLIST_FIELDS = ("Deliverables", "Scope (in)")
CHECKLIST_CATS = ("deliverables", "scope")

# Deterministic flags from the problem statement — not model-invented.
VAGUE_TERMS = (
    "modern", "simple", "quickly", "asap", "nice", "clean", "premium",
    "user-friendly", "intuitive", "scalable", "fast", "soon", "world-class",
    "world class", "like uber", "like amazon", "etc", "and so on",
)

REQUIRED_DECISIONS = (
    ("Pages / sitemap", r"\b(pages?|sitemap|homepage|landing page|about us|multi[- ]page)\b"),
    ("Features / what it must do", r"\b(login|payment|booking|order|checkout|dashboard|account|feature|portal)\b"),
    ("Content owner", r"\b(content|copy|photos?|images?|logo|branding|graphics)\b"),
    ("Deadline", r"\b(week|month|deadline|launch|by next|asap|quickly|days?)\b"),
    ("Definition of done", r"\b(done|acceptance|success|mvp|definition of done|ready)\b"),
)


def find_span(text, quote):
    """Return (start, end) of quote inside text, ignoring case, spacing and curly quotes. None if absent."""
    quote = (quote or "").strip()
    if len(quote) < 3:
        return None
    t = (text or "").translate(_TR)
    tokens = quote.translate(_TR).split()
    if not tokens:
        return None
    pattern = r"\s+".join(re.escape(tok) for tok in tokens)
    m = re.search(pattern, t, flags=re.IGNORECASE)
    return (m.start(), m.end()) if m else None


def find_vague_terms(text):
    """Return every vague/subjective phrase that actually appears in the request."""
    t = (text or "").translate(_TR)
    found, seen = [], set()
    for term in VAGUE_TERMS:
        pattern = r"\b" + re.escape(term).replace(r"\ ", r"\s+") + r"\b"
        for m in re.finditer(pattern, t, flags=re.IGNORECASE):
            key = (m.start(), m.end())
            if key in seen:
                continue
            seen.add(key)
            found.append({"term": t[m.start():m.end()], "span": [m.start(), m.end()]})
    found.sort(key=lambda x: x["span"][0])
    return found


def missing_decisions(text, claims):
    """If a required kickoff decision has no supporting words, add a Missing claim."""
    t = (text or "").translate(_TR)
    existing = {(c.get("category") or "").lower() + "|" + (c.get("note") or "").lower() for c in claims}
    extra = []
    for label, pattern in REQUIRED_DECISIONS:
        if re.search(pattern, t, flags=re.IGNORECASE):
            continue
        note = "%s is not settled in the request." % label
        if ("gap|" + note.lower()) in existing:
            continue
        extra.append({
            "quote": "",
            "label": "missing",
            "category": "gap",
            "note": note,
            "span": None,
            "downgraded": False,
            "from_reply": False,
        })
    return extra


def _overlap(a, b):
    a, b = (a or "").strip().lower(), (b or "").strip().lower()
    if not a or not b:
        return False
    return a == b or a in b or b in a


_CHATTY = re.compile(
    r"^(no|yes|yeah|yep|nah|ok|okay|sure|please|just|i think|we think|not sure)\b"
    r"|^(no,\s+|yes,\s+)"
    r"|\b(keep it simple|for now|maybe later|as discussed)\b",
    re.IGNORECASE,
)


def _is_concrete_checklist_item(text):
    """Reject chatty replies, Out of scope, and tiny fragments."""
    t = (text or "").strip()
    if len(t) < 8:
        return False
    low = t.lower()
    if low in ("to be confirmed", "tbc") or "to be confirmed" in low:
        return False
    if low.startswith("out of scope") or "out of scope" in low:
        return False
    if _CHATTY.search(t):
        return False
    return True


def build_checklist(brief, claims):
    """Only concrete confirmed Deliverables / Scope (in). Never Out of scope, chat, or Goal copies."""
    items, seen = [], []

    def add(item, status, quote=""):
        text = (item or "").strip()
        if not text or len(text) < 3:
            return
        if status == "confirmed" and not _is_concrete_checklist_item(text):
            return
        key = text.lower()
        if any(_overlap(key, s) for s in seen):
            return
        seen.append(key)
        items.append({"item": text, "status": status, "quote": quote or ""})

    confirmed_fields = set()
    for b in brief or []:
        field = b.get("field")
        if field not in CHECKLIST_FIELDS:
            continue
        if b.get("status") == "confirmed" and _is_concrete_checklist_item(b.get("value") or ""):
            confirmed_fields.add(field)
            add(b.get("value") or "", "confirmed", b.get("quote") or "")
    for c in claims or []:
        if c.get("label") != "confirmed":
            continue
        if (c.get("category") or "").lower() not in CHECKLIST_CATS:
            continue
        add(c.get("quote") or "", "confirmed", c.get("quote") or "")
    for field in CHECKLIST_FIELDS:
        if field not in confirmed_fields:
            add("%s — To be confirmed" % field, "tbc", "")
    if not items:
        add("Deliverables — To be confirmed", "tbc", "")
    return items[:8]


def normalize_claim(c, text, from_reply=False):
    """Re-check a claim against source text. Used by verify_analysis and clean_previous_claims."""
    if not isinstance(c, dict):
        return None
    label = LABEL_MAP.get(c.get("label"), c.get("label"))
    if label not in LABELS:
        return None
    quote = str(c.get("quote") or "")[:300].strip()
    span = find_span(text, quote) if label != "missing" else None
    downgraded = False
    if label == "confirmed" and span is None:
        label, downgraded = "unclear", True
    elif c.get("downgraded") and label != "confirmed":
        downgraded = True
    return {
        "quote": quote if span else "",
        "label": label,
        "category": str(c.get("category") or "")[:40],
        "note": str(c.get("note") or "")[:300],
        "span": list(span) if span else None,
        "downgraded": bool(downgraded),
        "from_reply": bool(from_reply or c.get("from_reply")),
    }


def dedupe_claims(claims):
    seen, out = set(), []
    for c in claims or []:
        quote = (c.get("quote") or "").strip().lower()
        cat = (c.get("category") or "").lower()
        note = (c.get("note") or "").strip().lower()
        key = (c.get("label"), quote, cat, note)
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


def verify_analysis(raw, text):
    claims, downgraded = [], 0
    for c in raw.get("claims", []):
        item = normalize_claim(c, text, from_reply=False)
        if not item:
            continue
        if item["downgraded"]:
            downgraded += 1
        claims.append(item)

    by_field = {b.get("field"): b for b in raw.get("brief", []) if isinstance(b, dict)}
    brief = []
    for f in FIELDS:
        b = by_field.get(f, {})
        value = (b.get("value") or "").strip()
        status = b.get("status", "tbc")
        if status not in ("confirmed", "tbc"):
            status = "tbc"
        quote = (b.get("quote") or "").strip()
        suggestion = ""
        if status == "confirmed" and find_span(text, quote) is None:
            suggestion, value, status, quote = value, "To be confirmed", "tbc", ""
            downgraded += 1
        if status != "confirmed" or not value:
            value, status = "To be confirmed", "tbc"
        brief.append({"field": f, "value": value, "status": status, "quote": quote, "suggestion": suggestion})

    alerts = []
    for a in raw.get("alerts", []):
        if not isinstance(a, dict):
            continue
        e, n = find_span(text, a.get("earlier_quote")), find_span(text, a.get("new_quote"))
        if e and n:
            alerts.append({
                "type": a.get("type") if a.get("type") in ("contradiction", "scope_change") else "contradiction",
                "message": str(a.get("message") or ""),
                "earlier_quote": str(a.get("earlier_quote") or "").strip(),
                "new_quote": str(a.get("new_quote") or "").strip(),
            })

    questions = sorted(raw.get("questions", []), key=lambda q: q.get("priority", q.get("rank", 9)))[:8]
    questions = [{
        "question": q.get("question", ""),
        "why": q.get("why", ""),
        "rank": i + 1,
        "priority": i + 1,
        "options": [o for o in q.get("options", []) if o][:4],
    } for i, q in enumerate(questions) if q.get("question")]

    claims.extend(missing_decisions(text, claims))
    claims = dedupe_claims(claims)
    vague = find_vague_terms(text)
    checklist = build_checklist(brief, claims)
    confirmed = sum(1 for b in brief if b["status"] == "confirmed")
    breakdown = readiness_breakdown(brief, claims, vague, downgraded)
    return {
        "summary": raw.get("summary", ""),
        "claims": claims,
        "questions": questions,
        "brief": brief,
        "alerts": alerts,
        "checklist": checklist,
        "vague_terms": vague,
        "readiness": round(100 * confirmed / len(FIELDS)),
        "readiness_breakdown": breakdown,
        "stats": {
            "checked": len(claims),
            "downgraded": downgraded,
            "vague": len(vague),
            "missing": breakdown["missing_count"],
            "tbc_fields": breakdown["tbc_count"],
            "confirmed_fields": confirmed,
            "total_fields": len(FIELDS),
        },
    }


def readiness_breakdown(brief, claims, vague, downgraded):
    """Deterministic 'why not ready yet' — no model involved."""
    tbc = [b.get("field") for b in brief or [] if b.get("status") != "confirmed"]
    missing = [c.get("note") for c in claims or [] if c.get("label") == "missing" and c.get("note")]
    blockers = []
    if tbc:
        blockers.append("%d brief field%s still To be confirmed" % (len(tbc), "" if len(tbc) == 1 else "s"))
    if missing:
        blockers.append("%d kickoff decision%s missing" % (len(missing), "" if len(missing) == 1 else "s"))
    if vague:
        blockers.append("%d vague term%s in the wording" % (len(vague), "" if len(vague) == 1 else "s"))
    if downgraded:
        blockers.append("%d invented citation%s downgraded" % (downgraded, "" if downgraded == 1 else "s"))
    ready = not tbc and not missing
    if ready:
        why = "Verified fields are confirmed. Still send remaining questions if anything is vague."
    else:
        why = "Work should not start yet — " + "; ".join(blockers) + "."
    return {
        "ready": ready,
        "why_not_ready": why,
        "blockers": blockers,
        "tbc_fields": tbc,
        "tbc_count": len(tbc),
        "missing_decisions": missing,
        "missing_count": len(missing),
        "vague": len(vague or []),
        "downgraded": int(downgraded or 0),
    }


SCOPE_FIELDS = ("Scope (in)", "Deliverables", "Out of scope", "Goal")


def detect_reply_alerts(prev, new):
    """Flag contradictions and scope creep when a reply changes a confirmed field."""
    old = {b.get("field"): b for b in prev or [] if isinstance(b, dict)}
    alerts = []
    for b in new or []:
        if not isinstance(b, dict) or not b.get("field"):
            continue
        o = old.get(b["field"])
        if not o:
            continue
        old_val = (o.get("value") or "").strip()
        new_val = (b.get("value") or "").strip()
        if old_val.lower() == new_val.lower():
            continue
        old_ok = o.get("status") == "confirmed" and old_val not in ("", "To be confirmed")
        new_ok = b.get("status") == "confirmed" and new_val not in ("", "To be confirmed")
        if not old_ok or not new_ok:
            continue
        kind = "scope_change" if b["field"] in SCOPE_FIELDS else "contradiction"
        if kind == "scope_change":
            message = "%s grew or shifted after the client reply (%s → %s). Confirm this is extra work, not the original brief." % (b["field"], old_val, new_val)
        else:
            message = "%s now conflicts with the earlier confirmed wording (%s → %s). Do not silently overwrite the first request." % (b["field"], old_val, new_val)
        alerts.append({
            "type": kind,
            "message": message,
            "field": b["field"],
            "earlier_quote": (o.get("quote") or old_val)[:200],
            "new_quote": (b.get("quote") or new_val)[:200],
            "before": old_val,
            "after": new_val,
        })
    return alerts


def merge_alerts(*groups):
    seen, out = set(), []
    for group in groups:
        for a in group or []:
            if not isinstance(a, dict):
                continue
            key = (a.get("type"), a.get("field"), a.get("message"), a.get("earlier_quote"), a.get("new_quote"))
            if key in seen:
                continue
            seen.add(key)
            out.append(a)
    return out


def clean_previous_claims(claims, text, limit=40):
    """Claims sent back by the browser are re-checked, never trusted."""
    out = []
    for c in (claims or [])[:limit]:
        item = normalize_claim(c, text, from_reply=bool(isinstance(c, dict) and c.get("from_reply")))
        if item:
            out.append(item)
    return out


def merge_claims(previous_claims, new_claims, text):
    """Keep verified history, tag reply claims, refresh missing decisions, drop duplicates."""
    kept = clean_previous_claims(previous_claims, text)
    fresh = []
    for c in new_claims or []:
        if (c.get("category") or "").lower() == "gap":
            continue
        item = dict(c)
        item["from_reply"] = True
        fresh.append(item)
    merged = [c for c in dedupe_claims(kept + fresh) if (c.get("category") or "").lower() != "gap"]
    merged.extend(missing_decisions(text, merged))
    return dedupe_claims(merged)


def diff_briefs(prev, new):
    """Deterministic change log between two brief versions (no model involved)."""
    old = {b.get("field"): b for b in prev or [] if isinstance(b, dict)}
    log = []
    for b in new or []:
        if not isinstance(b, dict) or not b.get("field"):
            continue
        o = old.get(b["field"])
        if not o:
            if b.get("status") == "confirmed" and (b.get("value") or "") not in ("", "To be confirmed"):
                log.append({"field": b["field"], "kind": "filled", "before": "To be confirmed", "after": b["value"]})
            continue
        if o.get("value") == b.get("value") and o.get("status") == b.get("status"):
            continue
        old_tbc = o.get("status") == "tbc" or (o.get("value") or "") in ("", "To be confirmed")
        now_ok = b.get("status") == "confirmed"
        old_ok = o.get("status") == "confirmed" and (o.get("value") or "") not in ("", "To be confirmed")
        if old_ok and (o.get("value") or "").strip().lower() != (b.get("value") or "").strip().lower():
            kind = "scope_change" if b["field"] in SCOPE_FIELDS else "contradiction"
        elif old_tbc and now_ok:
            kind = "filled"
        else:
            kind = "changed"
        log.append({
            "field": b["field"],
            "kind": kind,
            "before": str(o.get("value") or "To be confirmed"),
            "after": b.get("value") or "",
        })
    return log
