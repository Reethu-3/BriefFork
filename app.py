"""BriefFork Flask application routes."""
import os
import threading
import time
from collections import defaultdict, deque

from dotenv import load_dotenv

load_dotenv()

from flask import Flask, jsonify, request, send_from_directory  # noqa: E402

from review import ReviewError, analyze_review, analyze_update  # noqa: E402
from reconcile import dedupe_checklist, drop_repeated_conflicts, reconcile_claims  # noqa: E402
from verifier import (  # noqa: E402
    build_checklist,
    detect_reply_alerts,
    diff_briefs,
    find_vague_terms,
    hold_contradicted_fields,
    merge_alerts,
    merge_claims,
    readiness_breakdown,
    reply_turn_number,
    stamp_change_log,
    verify_analysis,
)

app = Flask(__name__, static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = 120_000

MAX_CHARS = 8000
MAX_REPLY_CHARS = 8000
MAX_SOURCE_CHARS = 18000

# Only these exact built-in examples are cached. Visitor-entered text is never cached.
EXAMPLES = {
    "Build a modern website quickly.",
    "We need a modern marketing website for our design studio. It should show our portfolio, a services page, and a contact form. We want it to look premium and work well on phones. Timeline is about six weeks. We have not decided on a CMS yet.",
    "Build a restaurant booking website where guests can reserve a table, see the menu, and get confirmation by email. It should work on mobile. We want it ready in about two months. We have not decided whether to take deposits or handle waitlists yet.",
    "We want an e-commerce store for handmade jewellery with product pages, cart, checkout and order tracking. Customers should be able to pay online. We need a first version next quarter. We have not confirmed which payment providers or shipping partners to use.",
    "Build an Uber-like app for local courier deliveries. Riders and customers need separate accounts, live tracking, and in-app payments. We are aiming for an MVP in 12 weeks. We have not decided on the map provider or how driver payouts will work.",
    "We need a website for our bakery where customers can view products and place orders. It should work on mobile. We want it ready in about two months. We have not decided payment methods or delivery options yet.",
}
CACHE_TTL = 3600
_cache = {}

RATE_LIMIT, RATE_WINDOW = 20, 60  # requests per IP per minute
_hits = defaultdict(deque)
_lock = threading.Lock()


def _rate_limited():
    ip = (
        request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        or request.remote_addr
        or "?"
    )
    now = time.time()
    with _lock:
        q = _hits[ip]
        while q and now - q[0] > RATE_WINDOW:
            q.popleft()
        if len(q) >= RATE_LIMIT:
            return True
        q.append(now)
    return False


def _effective_confirmed(brief):
    """Count confirmed fields, excluding values held because of an unresolved conflict."""
    return sum(
        1
        for item in (brief or [])
        if isinstance(item, dict)
        and item.get("status") == "confirmed"
        and not item.get("pending_conflict")
    )


def run_analysis(text):
    start = time.perf_counter()
    raw = analyze_review(text)
    result = verify_analysis(raw, text)
    result["checklist"] = dedupe_checklist(result.get("checklist"))
    result["source_text"] = text
    result["analysis_time"] = round(time.perf_counter() - start, 2)
    return result


@app.after_request
def no_store(resp):
    if request.path in ("/review", "/update", "/health"):
        resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@app.get("/")
def home():
    return send_from_directory("static", "index.html")


@app.get("/health")
def health():
    return jsonify(ok=True)


@app.post("/review")
def review():
    data = request.get_json(silent=True)
    data = data if isinstance(data, dict) else {}
    text = data.get("text")
    text = text.strip() if isinstance(text, str) else ""

    if not text:
        return jsonify(error="Please paste a project request."), 400
    if len(text) > MAX_CHARS:
        return jsonify(error=f"Please keep the request under {MAX_CHARS} characters."), 400

    if text in EXAMPLES:
        hit = _cache.get(text)
        if hit and time.time() - hit[0] < CACHE_TTL:
            return jsonify(dict(hit[1], cached=True))

    if _rate_limited():
        return jsonify(error="Too many requests. Please wait a minute and try again."), 429

    try:
        result = run_analysis(text)
    except ReviewError as e:
        return jsonify(error=e.message), e.status
    except Exception:
        # Never log request bodies — they may contain confidential client text.
        app.logger.exception("Analysis failed")
        return jsonify(error="Analysis failed. Please try again."), 502

    if text in EXAMPLES:
        _cache[text] = (time.time(), result)
    return jsonify(result)


@app.post("/update")
def update():
    data = request.get_json(silent=True)
    data = data if isinstance(data, dict) else {}

    def _s(v):
        return v.strip() if isinstance(v, str) else ""

    def _l(v):
        return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []

    source = _s(data.get("source_text") or data.get("original"))
    reply = _s(data.get("reply"))
    previous_brief = _l(data.get("previous_brief"))
    previous_claims = _l(data.get("previous_claims"))
    previous_alerts = _l(data.get("previous_alerts"))

    if not source or not reply:
        return jsonify(error="Original request and client reply are required."), 400
    if len(reply) > MAX_REPLY_CHARS:
        return jsonify(error=f"Please keep the reply under {MAX_REPLY_CHARS} characters."), 400
    if len(source) + len(reply) > MAX_SOURCE_CHARS:
        return jsonify(error="This conversation is too long. Please start a new analysis."), 400
    if _rate_limited():
        return jsonify(error="Too many requests. Please wait a minute and try again."), 429

    combined = source + "\n\n[CLIENT REPLY]\n" + reply
    start = time.perf_counter()
    try:
        raw = analyze_update(source, reply, previous_brief)
        result = verify_analysis(raw, combined)
    except ReviewError as e:
        return jsonify(error=e.message), e.status
    except Exception:
        # Never log source text or client replies.
        app.logger.exception("Client reply analysis failed")
        return jsonify(error="Reply analysis failed. Please try again."), 502

    result["claims"] = merge_claims(previous_claims, result["claims"], combined)
    # Carry unresolved conflicts across reply turns until the builder explicitly chooses.
    pending_previous_alerts = [
        a for a in previous_alerts
        if isinstance(a, dict) and (a.get("pending") or a.get("needs_choice"))
    ]
    alerts = merge_alerts(
        pending_previous_alerts,
        result.get("alerts"),
        detect_reply_alerts(previous_brief, result["brief"]),
    )
    change_log = diff_briefs(previous_brief, result["brief"])
    change_log = drop_repeated_conflicts(change_log, previous_brief)
    result["brief"], result["alerts"] = hold_contradicted_fields(
        previous_brief, result["brief"], alerts
    )
    result["claims"] = reconcile_claims(result["claims"], result["brief"])

    turn = reply_turn_number(combined)
    result["reply_turn"] = turn
    result["change_log"] = stamp_change_log(
        change_log, turn, reply, previous_brief, result["brief"]
    )

    # Rebuild derived data after contradiction handling. A field held at its earlier
    # value is still disputed, so it must not count as confirmed until the user chooses.
    result["checklist"] = dedupe_checklist(build_checklist(result["brief"], result["claims"]))
    result["vague_terms"] = find_vague_terms(combined)
    down = sum(1 for c in result["claims"] if c.get("downgraded")) + sum(
        1 for b in result["brief"] if b.get("suggestion")
    )
    bd = readiness_breakdown(
        result["brief"], result["claims"], result["vague_terms"], down
    )
    confirmed = _effective_confirmed(result["brief"])
    total = len(result["brief"])

    result["readiness"] = round(100 * confirmed / total) if total else 0
    result["readiness_breakdown"] = bd
    result["stats"] = result.get("stats") or {}
    result["stats"]["checked"] = len(result["claims"])
    result["stats"]["downgraded"] = down
    result["stats"]["vague"] = len(result["vague_terms"])
    result["stats"]["missing"] = bd["missing_count"]
    result["stats"]["tbc_fields"] = bd["tbc_count"]
    result["stats"]["pending_conflicts"] = bd["pending_conflict_count"]
    result["stats"]["confirmed_fields"] = confirmed
    result["stats"]["total_fields"] = total
    result["source_text"] = combined
    result["analysis_time"] = round(time.perf_counter() - start, 2)
    return jsonify(result)


if __name__ == "__main__":
    debug = os.getenv("FLASK_DEBUG", "").strip().lower() in {"1", "true", "yes"}
    # 5050 avoids macOS AirPlay Receiver, which may use port 5000.
    port = int(os.getenv("PORT", "5050"))
    app.run(host="0.0.0.0", debug=debug, port=port)
