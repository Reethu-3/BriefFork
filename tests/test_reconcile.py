import unittest

from reconcile import dedupe_checklist, drop_repeated_conflicts, reconcile_claims


def claim(label, cat, quote="", note="", from_reply=False):
    return {"label": label, "category": cat, "quote": quote, "note": note, "from_reply": from_reply}


def field(name, value, status="confirmed", **extra):
    return dict({"field": name, "value": value, "status": status}, **extra)


class StaleClaims(unittest.TestCase):
    def test_missing_budget_dropped_once_budget_confirmed(self):
        claims = [claim("missing", "budget", note="Budget is completely absent."),
                  claim("confirmed", "budget", "5,000 - 10,000", from_reply=True)]
        out = reconcile_claims(claims, [field("Budget", "5,000 - 10,000")])
        self.assertEqual([c["label"] for c in out], ["confirmed"])

    def test_missing_budget_kept_while_budget_unconfirmed(self):
        claims = [claim("missing", "budget", note="Budget is completely absent.")]
        self.assertEqual(len(reconcile_claims(claims, [field("Budget", "To be confirmed", "tbc")])), 1)

    def test_missing_kept_while_field_in_conflict(self):
        claims = [claim("missing", "timeline", note="No date.")]
        brief = [field("Timeline", "Next quarter", pending_conflict=True)]
        self.assertEqual(len(reconcile_claims(claims, brief)), 1)

    def test_unclear_replaced_by_more_specific_confirmed_quote(self):
        claims = [claim("unclear", "timeline", "next quarter"),
                  claim("confirmed", "timeline", "Early next quarter", from_reply=True)]
        out = reconcile_claims(claims, [])
        self.assertEqual([c["label"] for c in out], ["confirmed"])

    def test_still_vague_wording_is_kept(self):
        claims = [claim("unclear", "design", "modern"),
                  claim("confirmed", "design", "Partially ready", from_reply=True)]
        out = reconcile_claims(claims, [field("Design and content", "Partially ready")])
        self.assertEqual(len(out), 2)

    def test_scope_and_gap_claims_never_pruned(self):
        claims = [claim("missing", "scope", note="Pages not listed."),
                  claim("missing", "gap", note="Deadline is not settled in the request.")]
        brief = [field("Scope (in)", "Shop"), field("Out of scope", "None")]
        self.assertEqual(len(reconcile_claims(claims, brief)), 2)

    def test_junk_input_does_not_crash(self):
        self.assertEqual(reconcile_claims(None, "x"), [])
        self.assertEqual(reconcile_claims(["a", 3, None], [None]), [])


class RepeatedConflicts(unittest.TestCase):
    prev = [field("Timeline", "Next quarter", pending_conflict=True, proposed_value="Early next quarter")]

    def test_same_pending_conflict_not_logged_again(self):
        log = [{"field": "Timeline", "kind": "contradiction", "before": "Next quarter", "after": "Early next quarter"}]
        self.assertEqual(drop_repeated_conflicts(log, self.prev), [])

    def test_a_different_new_value_is_still_logged(self):
        log = [{"field": "Timeline", "kind": "contradiction", "before": "Next quarter", "after": "In two weeks"}]
        self.assertEqual(len(drop_repeated_conflicts(log, self.prev)), 1)

    def test_other_changes_and_fields_untouched(self):
        log = [{"field": "Budget", "kind": "filled", "before": "To be confirmed", "after": "5,000"},
               {"field": "Success criteria", "kind": "filled", "before": "To be confirmed", "after": "User engagement"}]
        self.assertEqual(len(drop_repeated_conflicts(log, self.prev)), 2)

    def test_resolved_conflict_is_not_suppressed(self):
        prev = [field("Timeline", "Next quarter", pending_conflict=False, proposed_value="Early next quarter")]
        log = [{"field": "Timeline", "kind": "contradiction", "before": "Next quarter", "after": "Early next quarter"}]
        self.assertEqual(len(drop_repeated_conflicts(log, prev)), 1)

    def test_junk_input_does_not_crash(self):
        self.assertEqual(drop_repeated_conflicts(None, None), [])


class Checklist(unittest.TestCase):
    def test_duplicate_evidence_is_merged_keeping_fuller_text(self):
        items = [
            {"item": "Product pages, cart, checkout, order tracking, online payments", "status": "confirmed",
             "quote": "product pages, cart, checkout and order tracking"},
            {"item": "E-commerce website", "status": "confirmed", "quote": "e-commerce store"},
            {"item": "product pages, cart, checkout and order tracking", "status": "confirmed",
             "quote": "product pages, cart, checkout and order tracking"},
            {"item": "Customers should be able to pay online", "status": "confirmed",
             "quote": "Customers should be able to pay online"},
        ]
        out = dedupe_checklist(items)
        self.assertEqual(len(out), 3)
        self.assertEqual(out[0]["item"], "Product pages, cart, checkout, order tracking, online payments")

    def test_different_items_are_kept(self):
        items = [{"item": "Deliverables - To be confirmed", "status": "tbc", "quote": ""},
                 {"item": "Scope (in) - To be confirmed", "status": "tbc", "quote": ""}]
        self.assertEqual(len(dedupe_checklist(items)), 2)

    def test_junk_input_does_not_crash(self):
        self.assertEqual(dedupe_checklist(None), [])


if __name__ == "__main__":
    unittest.main()