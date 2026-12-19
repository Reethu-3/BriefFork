import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["GEMINI_API_KEY"] = "test-key"

import app as app_module  # noqa: E402
import requests  # noqa: E402
import review  # noqa: E402
from verifier import build_checklist, clean_previous_claims, diff_briefs, find_span, find_vague_terms, missing_decisions, verify_analysis  # noqa: E402

TEXT = "Build a modern website quickly."


def raw_ok():
    return {
        "summary": "Not ready.",
        "claims": [
            {"quote": "website", "label": "confirmed", "category": "deliverables", "note": "Asks for a website."},
            {"quote": "modern", "label": "unclear", "category": "design", "note": "Subjective."},
            {"quote": "needs 10 pages", "label": "confirmed", "category": "scope", "note": "Invented."},
            {"quote": "", "label": "missing", "category": "budget", "note": "No budget."},
        ],
        "questions": [{"question": "B?", "priority": 2, "options": ["a", "b"]},
                      {"question": "A?", "priority": 1, "options": ["a", "b"]}],
        "brief": [{"field": "Deliverables", "value": "A website", "status": "confirmed", "quote": "website"},
                  {"field": "Scope (in)", "value": "10 pages", "status": "confirmed", "quote": "needs 10 pages"}],
        "alerts": [{"type": "scope_change", "message": "x", "earlier_quote": "website", "new_quote": "made up"}],
    }


class FakeResp:
    def __init__(self, status=200, body=None, text=""):
        self.status_code, self._body, self.text = status, body, text
        self.ok = 200 <= status < 300

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


def gemini_body(obj):
    return {"candidates": [{"content": {"parts": [{"text": json.dumps(obj)}]}}]}


class FakeSession:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def post(self, url, headers=None, json=None, timeout=None):
        self.calls.append({"url": url, "json": json, "timeout": timeout})
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class VerifierTests(unittest.TestCase):
    def test_find_span_tolerates_case_and_spacing(self):
        self.assertEqual(find_span("Build a  Modern\nwebsite", "modern website"), (9, 23))
        self.assertIsNone(find_span(TEXT, "ab"))

    def test_invented_confirmed_claim_is_downgraded(self):
        out = verify_analysis(raw_ok(), TEXT)
        labels = {c["note"]: c["label"] for c in out["claims"]}
        self.assertEqual(labels["Asks for a website."], "confirmed")
        self.assertEqual(labels["Invented."], "unclear")
        self.assertTrue([c for c in out["claims"] if c["note"] == "Invented."][0]["downgraded"])

    def test_legacy_labels_are_mapped(self):
        raw = {"claims": [{"quote": "modern", "label": "assumed", "category": "", "note": ""},
                          {"quote": "website", "label": "stated", "category": "", "note": ""},
                          {"quote": "quickly", "label": "conflict", "category": "", "note": ""}]}
        labels = [c["label"] for c in verify_analysis(raw, TEXT)["claims"]]
        self.assertEqual(labels[:3], ["unclear", "confirmed", "unclear"])
        self.assertTrue(all(x == "missing" for x in labels[3:]))

    def test_brief_never_confirms_without_quote(self):
        out = verify_analysis(raw_ok(), TEXT)
        brief = {b["field"]: b for b in out["brief"]}
        self.assertEqual(brief["Deliverables"]["status"], "confirmed")
        self.assertEqual(brief["Scope (in)"]["value"], "To be confirmed")
        self.assertEqual(brief["Scope (in)"]["suggestion"], "10 pages")
        self.assertEqual(out["readiness"], 10)
        self.assertEqual(len(out["brief"]), 10)

    def test_questions_sorted_and_alerts_need_real_quotes(self):
        out = verify_analysis(raw_ok(), TEXT)
        self.assertEqual([q["question"] for q in out["questions"]], ["A?", "B?"])
        self.assertEqual(out["alerts"], [])

    def test_clean_previous_claims_rechecks_everything(self):
        bad = [{"quote": "not there", "label": "confirmed", "note": "x"}, "junk",
               {"quote": "website", "label": "confirmed", "note": "ok"}, {"label": "weird"}]
        out = clean_previous_claims(bad, TEXT)
        self.assertEqual([c["label"] for c in out], ["unclear", "confirmed"])
        self.assertTrue(out[0]["downgraded"])
        self.assertFalse(out[1]["downgraded"])
        self.assertFalse(out[0]["from_reply"])
        self.assertEqual(out[1]["span"], [15, 22])

    def test_vague_terms_are_found_in_the_canonical_request(self):
        hits = find_vague_terms(TEXT)
        terms = {h["term"].lower() for h in hits}
        self.assertIn("modern", terms)
        self.assertIn("quickly", terms)
        gaps = missing_decisions(TEXT, [])
        notes = " ".join(g["note"].lower() for g in gaps)
        self.assertIn("pages", notes)
        checklist = build_checklist(
            [{"field": "Deliverables", "value": "A website", "status": "confirmed", "quote": "website"}],
            [{"label": "confirmed", "category": "deliverables", "quote": "website"}],
        )
        self.assertTrue(any(i["status"] == "confirmed" for i in checklist))

    def test_diff_briefs(self):
        prev = [{"field": "Timeline", "value": "To be confirmed", "status": "tbc"},
                {"field": "Budget", "value": "10k", "status": "confirmed"}]
        new = [{"field": "Timeline", "value": "2 weeks", "status": "confirmed"},
               {"field": "Budget", "value": "20k", "status": "confirmed"}]
        log = diff_briefs(prev, new)
        self.assertEqual([(c["field"], c["kind"]) for c in log], [("Timeline", "filled"), ("Budget", "contradiction")])


class ReviewCallTests(unittest.TestCase):
    def setUp(self):
        self._orig, self._sleep = review.SESSION, review.time.sleep
        review.time.sleep = lambda s: None

    def tearDown(self):
        review.SESSION, review.time.sleep = self._orig, self._sleep
        os.environ.pop("GEMINI_MODEL", None)
        os.environ.pop("GEMINI_THINKING", None)

    def test_thinking_is_turned_down_for_each_model_family(self):
        self.assertEqual(review.thinking_config("gemini-2.5-flash"), {"thinkingBudget": 0})
        self.assertEqual(review.thinking_config("gemini-3.5-flash"), {"thinkingLevel": "minimal"})
        self.assertEqual(review.thinking_config("gemini-3.1-pro-preview"), {"thinkingLevel": "low"})
        self.assertIsNone(review.thinking_config("gemini-3.5-flash-lite"))
        self.assertIsNone(review.thinking_config("something-else"))
        os.environ["GEMINI_THINKING"] = "low"
        self.assertEqual(review.thinking_config("gemini-3.5-flash"), {"thinkingLevel": "low"})

    def test_successful_call_sends_small_fast_request(self):
        os.environ["GEMINI_MODEL"] = "gemini-3.5-flash"
        fake = FakeSession(FakeResp(200, gemini_body(raw_ok())))
        review.SESSION = fake
        out = review.analyze_review(TEXT)
        self.assertEqual(out["summary"], "Not ready.")
        sent = fake.calls[0]
        self.assertIn("gemini-3.5-flash", sent["url"])
        self.assertEqual(sent["json"]["generationConfig"]["thinkingConfig"], {"thinkingLevel": "minimal"})
        self.assertLessEqual(sent["json"]["generationConfig"]["maxOutputTokens"], 2500)
        self.assertEqual(sent["timeout"], (5, 25))

    def test_bad_thinking_setting_retries_once_without_it(self):
        os.environ["GEMINI_MODEL"] = "gemini-3.5-flash"
        fake = FakeSession(FakeResp(400, text="Invalid thinking level"), FakeResp(200, gemini_body(raw_ok())))
        review.SESSION = fake
        review.analyze_review(TEXT)
        self.assertEqual(len(fake.calls), 2)
        self.assertNotIn("thinkingConfig", fake.calls[1]["json"]["generationConfig"])

    def test_timeout_retries_once_then_reports_clearly(self):
        fake = FakeSession(requests.Timeout(), requests.Timeout())
        review.SESSION = fake
        with self.assertRaises(review.ReviewError) as ctx:
            review.analyze_review(TEXT)
        self.assertEqual(len(fake.calls), 2)
        self.assertIn("too long", ctx.exception.message)

    def test_other_400_and_404_fail_immediately(self):
        review.SESSION = FakeSession(FakeResp(400, text="API key not valid"))
        with self.assertRaises(review.ReviewError):
            review.analyze_review(TEXT)
        fake = FakeSession(FakeResp(404, text="model not found"))
        review.SESSION = fake
        with self.assertRaises(review.ReviewError) as ctx:
            review.analyze_review(TEXT)
        self.assertEqual(len(fake.calls), 1)
        self.assertIn("GEMINI_MODEL", ctx.exception.message)

    def test_rate_limit_is_reported_as_429(self):
        review.SESSION = FakeSession(FakeResp(429), FakeResp(429))
        with self.assertRaises(review.ReviewError) as ctx:
            review.analyze_review(TEXT)
        self.assertEqual(ctx.exception.status, 429)

    def test_update_prompt_contains_previous_brief_and_reply(self):
        fake = FakeSession(FakeResp(200, gemini_body(raw_ok())))
        review.SESSION = fake
        review.analyze_update(TEXT, "Two weeks please", [{"field": "Timeline", "value": "To be confirmed"}])
        user = fake.calls[0]["json"]["contents"][0]["parts"][0]["text"]
        self.assertIn("[CLIENT REPLY]\nTwo weeks please", user)
        self.assertIn("- Timeline: To be confirmed", user)


class RouteTests(unittest.TestCase):
    def setUp(self):
        app_module.app.config["TESTING"] = True
        self.client = app_module.app.test_client()
        app_module._cache.clear()
        app_module._hits.clear()
        self.o_review, self.o_update = app_module.analyze_review, app_module.analyze_update
        self.calls = 0

    def tearDown(self):
        app_module.analyze_review, app_module.analyze_update = self.o_review, self.o_update

    def _counting(self):
        def fake(text):
            self.calls += 1
            return raw_ok()
        app_module.analyze_review = fake

    def test_review_and_validation(self):
        self._counting()
        self.assertEqual(self.client.post("/review", json={"text": ""}).status_code, 400)
        self.assertEqual(self.client.post("/review", json={"text": "x" * 8000}).status_code, 200)
        self.assertEqual(self.client.post("/review", json={"text": "x" * 8001}).status_code, 400)
        r = self.client.post("/review", json={"text": TEXT})
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertEqual(data["source_text"], TEXT)
        self.assertIn("analysis_time", data)

    def test_only_example_texts_are_cached(self):
        self._counting()
        self.client.post("/review", json={"text": TEXT})
        r = self.client.post("/review", json={"text": TEXT})
        self.assertEqual(self.calls, 1)
        self.assertTrue(r.get_json()["cached"])
        self.client.post("/review", json={"text": "My own private request about a logo."})
        self.client.post("/review", json={"text": "My own private request about a logo."})
        self.assertEqual(self.calls, 3)

    def test_update_merges_claims_and_builds_change_log(self):
        first = verify_analysis(raw_ok(), TEXT)
        reply_raw = {"summary": "Better.", "claims": [{"quote": "two weeks", "label": "confirmed", "category": "timeline", "note": "Deadline."}],
                     "questions": [{"question": "Budget?", "priority": 1, "options": ["a", "b"]}],
                     "brief": [{"field": "Timeline", "value": "Two weeks", "status": "confirmed", "quote": "two weeks"}],
                     "alerts": []}
        app_module.analyze_update = lambda s, r, b: reply_raw
        r = self.client.post("/update", json={"source_text": TEXT, "reply": "We need it in two weeks.",
                                              "previous_brief": first["brief"], "previous_claims": first["claims"]})
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertIn("[CLIENT REPLY]", data["source_text"])
        self.assertEqual(data["reply_turn"], 1)
        self.assertGreaterEqual(len(data["claims"]), len(first["claims"]) + 1)
        reply_hits = [c for c in data["claims"] if c.get("from_reply") and c.get("quote") == "two weeks"]
        self.assertTrue(reply_hits)
        self.assertEqual(reply_hits[0]["span"][0], data["source_text"].lower().index("two weeks"))
        self.assertIn(("Timeline", "filled"), [(c["field"], c["kind"]) for c in data["change_log"]])

    def test_update_validation_and_errors(self):
        self.assertEqual(self.client.post("/update", json={"source_text": TEXT}).status_code, 400)
        self.assertEqual(self.client.post("/update", json={"source_text": TEXT, "reply": "x" * 8001}).status_code, 400)

        def boom(*a):
            raise review.ReviewError("Gemini took too long to answer. Please try again.", 502)
        app_module.analyze_update = boom
        r = self.client.post("/update", json={"source_text": TEXT, "reply": "hi"})
        self.assertEqual(r.status_code, 502)
        self.assertIn("too long", r.get_json()["error"])

    def test_health(self):
        self.assertEqual(self.client.get("/health").get_json(), {"ok": True})


if __name__ == "__main__":
    unittest.main()
