"""Reproducibility checks that need only this package and the dataset: no model calls, reply cache or snapshot.

The packaged traces hold the submitted rows. Each row must pass the checker, and every case that never needed a
model reply must be rebuilt exactly.
"""
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CODE), str(CODE / "evaluation")]
csv.field_size_limit(10**8)

import checks
from agent import advisor, data, llm, pipeline, screen

# A trace with any of these steps used model replies, so it cannot be rebuilt without them.
MODEL_STEPS = {"creative_gate", "creative_idea", "creative_draft_unavailable", "creative_advice", "address_check"}


def _traces() -> dict:
    scored = {r["case_id"] for r in checks.requests()}
    found = {}
    for path in (CODE / "traces").glob("case_*.json"):
        if path.stem in scored:
            found[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    return found


class Packaged(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.traces = _traces()
        cls.requests = {r["case_id"]: r for r in checks.requests()}

    def test_every_scored_case_has_a_complete_trace(self):
        self.assertEqual(sorted(set(self.requests) - set(self.traces)), [])
        self.assertEqual([k for k, t in self.traces.items() if not t["complete"]], [])

    def test_packaged_rows_pass_the_checker(self):
        db = checks.Records()
        bad = {k: p for k, t in self.traces.items() if (p := checks.check(db, self.requests[k], t["output"]))}
        self.assertEqual(bad, {})

    def test_cases_without_model_replies_are_rebuilt_exactly(self):
        store = data.Store()
        with tempfile.TemporaryDirectory() as empty:
            model = llm.LLM(enabled=False, cache_dir=Path(empty))
            cases = [k for k, t in self.traces.items() if not MODEL_STEPS & {s["step"] for s in t["steps"]}]
            self.assertGreater(len(cases), 200)
            differs = [k for k in cases
                       if pipeline.run_case(store, model, self.requests[k])[0] != self.traces[k]["output"]]
        self.assertEqual(differs, [])


class Advice(unittest.TestCase):
    """The rules a drafted edit must pass, on a real video ad and no model."""

    @classmethod
    def setUpClass(cls):
        cls.store = data.Store()
        for request in data.read_requests():
            case = data.build_case(cls.store, request)
            lead = next((p for p in case.pairs if p.window and p.window[1] - p.window[0] >= 3000), None)
            if lead:
                cls.case, cls.lead = case, lead
                return

    def problems(self, **changes):
        draft = {"change_type": "on_screen_text", "why": "It tests a clearer next step.", "short_change": "a line",
                 "observed": [{"where": "end", "what": "closing frame"}], "peer_detail": "",
                 "proposed_change": "Hold the client's own button label on screen over the closing frame.",
                 "claims": [{"text": "the ad's button", "source_id": self.lead.ad_id}]}
        draft.update(changes)
        return " | ".join(advisor.validate(self.store, self.case, self.lead, None, draft, {}))

    def test_sound_draft_passes(self):
        self.assertEqual(self.problems(), "")

    def test_short_or_unserved_cut_is_rejected(self):
        low, high = self.lead.window
        text = "Cut the clip so that it keeps only the closing frame of the footage."
        self.assertIn("too short", self.problems(change_type="video_edit", proposed_change=text,
                                                 cut_window_ms=[low, low + 1200]))
        self.assertIn("outside the served", self.problems(change_type="video_edit", proposed_change=text,
                                                          cut_window_ms=[high, high + 5000]))

    def test_invented_wording_offers_and_emoji_are_rejected(self):
        self.assertIn("never used", self.problems(
            proposed_change="Add the on-screen line ‘Guaranteed lifetime savings tonight’ at the end."))
        self.assertIn("offer", self.problems(proposed_change="Add a banner over the last frame saying 50% discount."))
        self.assertIn("emoji", self.problems(proposed_change="Add a gift emoji 🎁 to the first caption line."))

    def test_unsupplied_source_is_rejected(self):
        self.assertIn("not supplied", self.problems(claims=[{"text": "x", "source_id": "outcome_report_0"}]))

    def test_fallback_never_counts_as_an_answer(self):
        fallback = {"element": "no change", "proposed_change": "Keep the current creative as delivered."}
        self.assertIn("unanswered", " ".join(screen.check(self.store, self.case, self.lead, None, fallback, {})))
        self.assertTrue(screen.unanswered(self.case, "", [fallback], [], True))

    def test_locked_caption_is_rejected(self):
        draft = {"change_type": "caption", "why": "w", "short_change": "s", "observed": [{"where": "a", "what": "b"}],
                 "proposed_change": "Shorten the caption to its opening sentence only, nothing else.",
                 "claims": [{"text": "caption", "source_id": self.lead.ad_id}]}
        self.assertIn("unchanged", " ".join(advisor.validate(self.store, self.case, self.lead, None, draft,
                                                             {"caption_locked": True})))


if __name__ == "__main__":
    unittest.main()
