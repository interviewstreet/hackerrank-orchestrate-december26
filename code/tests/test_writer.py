"""Tests for the explanation: numbers, rules and evidence, with texts written by hand. No API calls."""

import csv
import re
import unittest

from agent import (
    allocation, benchmark, comparison, config, data, evidence, experiments, findings, library, numbers,
    performance, reader, rules, writer,
)  # fmt: skip
from agent.claude import BAD_ANSWER, ClaudeError

EMPTY = {
    "calculations": [], "rationale": "Hold the spend until a result meets the limit.", "finished_test": [], "new_test": [],
    "creative_recommendations": [], "also_used": [],
}  # fmt: skip
ASKS = {"creative_idea": "x", "new_test": "x"}


class FakeClaude:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.messages = []

    def ask(self, label, system, content, schema, record, max_tokens):
        self.messages.append("\n".join(content))
        return self.answers.pop(0)


class WriterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.Dataset(config.Paths.dataset)
        cls.library = library.Library(cls.dataset.folder)

    def collect(self, case_id, reading=None, fairness=comparison.FAIR):
        reading = reading or reader.Reading(asks=ASKS)
        case = self.dataset.case(case_id)
        raw, peers = performance.get_performance(case), performance.get_peer_performance(case)
        test = comparison.get_comparison(case, raw, self.dataset.folder)
        judged = comparison.Fairness(fairness) if test else None
        results = comparison.combined_results(raw, test, judged, case.request)
        plan = allocation.allocate(case.request, results, reading.rules)
        propose, reason = experiments.proposal_decision(reading, results)
        return findings.Findings(
            case, self.dataset.folder, results, peers, reading, reader.notes_in_force(raw), plan,
            test=test, fairness=judged,
            breakdowns=comparison.get_breakdowns(results),
            benchmarks=benchmark.check_benchmark(case, raw, peers),
            options=experiments.test_options(reading, plan.unallocated_usd),
            propose=propose, propose_reason=reason,
        )  # fmt: skip

    def write(self, found, **changes):
        return writer.read_answer({**EMPTY, **changes}, found, findings.fact_sheet(found, self.library))

    def refused(self, found, reason, **changes):
        with self.assertRaises(ClaudeError) as caught:
            self.write(found, **changes)
        self.assertEqual(caught.exception.kind, BAD_ANSWER)
        self.assertIn(reason, str(caught.exception))


class NumberTest(WriterTest):
    def test_official_texts_pass(self):
        """The worked rationales use only facts and simple sums, so the check must accept them."""
        with (self.dataset.folder / "sample_output.csv").open(encoding="utf-8", newline="") as source:
            official = {row["case_id"]: row["rationale"] for row in csv.DictReader(source)}
        sums = {
            "case_05": [("100 * 22 / 53", "41.51"), ("100 * 22 / 77", "28.57")],
            "case_06": [("51 + 54", "$105"), ("18 + 19", "37"), ("(51 + 54) / (18 + 19)", "$2.84")],
            "case_07": [("13 + 13", "26"), ("14 + 14", "28")],
            "case_10": [("77 - 74", "$3")],
            "case_31": [("79 - 72", "$7")],
            "case_34": [("100 * 29 / 549", "5.28"), ("100 * 7 / 980", "0.71")],
            "case_636": [("60 - 2 * 25", "$10")],
            "case_637": [("2 * 25 - 30", "$20")],
        }
        for case_id, text in official.items():
            facts = numbers.read(findings.fact_sheet(self.collect(case_id), self.library))
            with self.subTest(case_id):
                extra = [numbers.check_calculation(*item, facts) for item in sums.get(case_id, [])]
                numbers.check(text, facts, extra)
                if extra:
                    with self.assertRaises(numbers.NumberError):
                        numbers.check(text, facts)

    def test_wrong_numbers_are_refused(self):
        found = self.collect("case_412")
        test = {"finished_test": [RuleTest.TEST]}
        self.write(found, **test, rationale="Use ad_146 in Seattle at $4.58 per order. Its 8.89% uninstall rate meets the 10% limit.")
        for text in (
            "Use ad_146 at $4.57 per order.",
            "Its uninstall rate is 8.9%.",
            "It costs $10 per order.",  # 10% is in the facts, $10 is not
            "The report arrives on June 9.",
            "Use ad_999.",
            "It brought in 193 orders.",
        ):
            with self.subTest(text):
                self.refused(found, "not in the facts", **test, rationale=text)

    def test_calculations_are_repeated(self):
        found = self.collect("case_412")
        right = {"what": "more orders", "formula": "192 - 104", "result": "88"}
        test = [RuleTest.TEST]
        self.write(found, finished_test=test, rationale="In this test it brought in 88 more orders.", calculations=[right])
        self.refused(found, "not 89", calculations=[{**right, "result": "89"}])
        self.refused(found, "not in the facts", calculations=[{**right, "formula": "193 - 104"}])
        for formula in ("__import__('os')", "192 ** 2", "192 / 0", "x"):
            self.refused(found, "formula", calculations=[{**right, "formula": formula}])

    def test_the_fact_sheet_stays_private(self):
        self.refused(self.collect("case_50"), "fact sheet", rationale="The fact sheet shows no caption.")

    def test_long_texts_are_refused(self):
        self.refused(self.collect("case_412"), "maximum", rationale="word " * 81)


class RuleTest(WriterTest):
    TEST = {"varied": ["opening line"], "held_fixed": ["video"], "finding": "The new opening line cost $4.58 per order."}
    NEW = {"arms": ["A", "B"], "varied": ["opening line"], "held_fixed": ["offer"], "decision_rule": "Switch if the second version is cheaper after both settle."}
    IDEA = {
        "action": "edit", "basis": "creative_detail", "ad_id": "ad_146", "element": "opening", "reason": "It shows the time clearly.",
        "proposed_change": "Start with the selector.", "reference": "“Pick the time that works for you”", "source_id": "ad_146",
    }  # fmt: skip

    def test_finished_test_is_reported_once(self):
        found = self.collect("case_412")
        [item] = self.write(found, finished_test=[self.TEST]).comparisons
        self.assertEqual((item["status"], item["comparison_id"], item["arms"]), ("analyzed", "ab-test_412", ["arm_01", "arm_02"]))
        self.refused(found, "exactly one entry")
        self.refused(self.collect("case_50"), "must be an empty list", finished_test=[self.TEST])

    def test_proposals_follow_the_decision_of_code(self):
        rule = {"kind": "test_only_if_zero", "quote": "x", "source_id": "x"}
        for case_id, ad_id, allowed in (("case_55", "ad_46", True), ("case_83", "ad_75", False)):
            reading = reader.Reading(asks=ASKS, rules=[rules.parse_rule({**rule, "ad_id": ad_id})])
            found = self.collect(case_id, reading)
            self.assertEqual(found.may_recommend, allowed)
            if allowed:
                self.assertEqual(self.write(found, new_test=[self.NEW]).comparisons[0]["status"], "proposed")
            else:
                self.refused(found, "must not be proposed", new_test=[self.NEW])
                self.refused(found, "not allowed", creative_recommendations=[{**self.IDEA, "ad_id": ad_id}])

    def test_costs_come_from_code(self):
        terms = reader.TestTerms("", "", "slot", 25, None, None, None, None, None, None, None, None)
        for case_id, available, fits in (("case_636", 60, True), ("case_637", 30, False)):
            found = self.collect(case_id, reader.Reading(asks=ASKS, test_terms=[terms]))
            [item] = self.write(found, new_test=[self.NEW]).comparisons
            self.assertEqual(
                (item["estimated_cost_usd"], item["available_for_test_usd"], item["fits_budget"]), (50, available, fits)
            )
            self.assertNotIn("fits_deadline", item)

    def test_one_offer_is_described_and_priced(self):
        shared = {"setup_fee_usd": None, "media_per_arm_usd": None, "start_date": "2026-02-22", "review_days": 2}
        offers = [
            reader.TestTerms("", "", "standard", total_cost_usd=28, people_needed_per_arm=24, people_per_arm_per_day=12,
                             people_available_per_arm=30, results_due="2026-02-25", **shared),
            reader.TestTerms("", "", "fast", total_cost_usd=22, people_needed_per_arm=16, people_per_arm_per_day=16,
                             people_available_per_arm=13, results_due="2026-02-25", **shared),
        ]  # fmt: skip
        found = self.collect("case_459", reader.Reading(asks=ASKS, test_terms=offers))
        self.assertIn("if you propose a test: standard", findings.fact_sheet(found, self.library))
        [item] = self.write(found, new_test=[self.NEW]).comparisons
        self.assertEqual((item["estimated_cost_usd"], item["fits_budget"], item["fits_deadline"]), (28, True, False))
        self.refused(found, "asks about a test")  # it must be described, although it is too late

    def test_no_ideas_unless_the_request_asks(self):
        found = self.collect("case_50", reader.Reading())
        self.refused(found, "not allowed", creative_recommendations=[{**self.IDEA, "ad_id": "ad_01"}])

    def test_ideas_need_real_details(self):
        found = self.collect("case_412")
        test = {"finished_test": [self.TEST]}
        [idea] = self.write(found, creative_recommendations=[self.IDEA], **test).creative_recommendations
        self.assertEqual(list(idea), ["ad_variant_id", "element", "reference", "proposed_change", "reason", "source_id"])
        for reason, change in (
            ("word for word", {"reference": "“Free coffee today”"}),
            ("not in the facts", {"reference": "0:27"}),
            ("not a record", {"source_id": "video-segment_99999"}),
            ("not one of the client's ads", {"ad_id": "ad_95"}),
        ):
            with self.subTest(reason):
                self.refused(found, reason, creative_recommendations=[{**self.IDEA, **change}], **test)

    def test_keep_needs_a_proven_improvement(self):
        """Passing, unfair and pending tests."""
        keep = {**self.IDEA, "action": "keep", "basis": "tested_result", "reference": ""}
        for case_id, fairness, ad_id, allowed in (
            ("case_412", comparison.FAIR, "ad_146", True),
            ("case_412", comparison.NOT_FAIR, "ad_146", False),
            ("case_161", comparison.FAIR, "ad_173", False),  # cheaper, but misses the return limit
            ("case_58", comparison.FAIR, "ad_184", False),  # pending
        ):
            found = self.collect(case_id, fairness=fairness)
            answer = {
                "finished_test": [{**self.TEST, "finding": "See the results of both arms in the table."}],
                "creative_recommendations": [{**keep, "ad_id": ad_id, "source_id": ad_id}],
            }
            with self.subTest(case_id=case_id, fairness=fairness):
                self.assertEqual(found.keep_tested, allowed)
                if allowed:
                    self.assertEqual(len(self.write(found, **answer).creative_recommendations), 1)
                else:
                    self.refused(found, "should be kept", **answer)


class EvidenceTest(WriterTest):
    def test_every_citation_is_real_and_available(self):
        checked = 0
        for case_id in self.dataset.scored:
            case = self.dataset.case(case_id)
            if case.request["objective"] == "net_value" and not case.request["outcome_value_usd"]:
                continue  # needs values that Claude reads first
            found = self.collect(case_id)
            refs = evidence.evidence_refs(found)
            ids = [ref["source_id"] for ref in refs]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertLessEqual(set(ids), evidence.known_records(case))
            self.assertFalse(set(ids) & {record.source_id for record in case.hidden}, case_id)
            self.assertNotIn("Used in the explanation.", [ref["detail"] for ref in refs])
            for row in found.results:
                if row.can_be_funded:
                    for source_id in (row.outcome.source_id or "").split(" + ") + [row.scope_id]:
                        self.assertTrue(not source_id or source_id in ids, case_id)
            checked += 1
        self.assertEqual(checked, 484)

    def test_unknown_and_future_records_are_refused(self):
        found = self.collect("case_83")
        hidden = next(record.source_id for record in found.case.hidden)
        for source_id in (hidden, "outcome-report_99999"):
            with self.assertRaises(evidence.EvidenceError):
                evidence.evidence_refs(found, [source_id])

    def test_batches_keep_their_own_counts(self):
        details = {ref["source_id"]: ref["detail"] for ref in evidence.evidence_refs(self.collect("case_412"))}
        self.assertEqual(details["outcome-report_1128"], "ad_146 in Seattle: 48 qualifying outcomes.")
        self.assertEqual(details["outcome-report_1130"], "ad_146 in Seattle: 144 qualifying outcomes.")
        self.assertIn("ab-test_412", details)


class SheetTest(WriterTest):
    def test_sheet_names_no_hidden_record(self):
        for case_id in ("case_01", "case_83", "case_68", "case_412"):
            found = self.collect(case_id)
            names = set(re.findall(r"[a-z-]+_\d+", findings.fact_sheet(found, self.library)))
            self.assertFalse(names & {record.source_id for record in found.case.hidden})

    def test_captions_are_always_there(self):
        sheet = findings.fact_sheet(self.collect("case_09", reader.Reading()), self.library)
        for ad_id in ("ad_38", "ad_40"):
            self.assertIn(self.dataset.ads[ad_id]["ad_copy"].split(".")[0], sheet)

    def test_peer_results_of_another_kind_are_labelled(self):
        found = self.collect("case_68")
        sheet = findings.fact_sheet(found, self.library)
        self.assertIn("72 confirmed results of ANOTHER kind (verified in store footwear sale)", sheet)
        [item] = found.benchmarks
        self.assertFalse(next(check for check in item.checks if check.what == "qualifying outcome").same)

    def test_video_details_stay_inside_the_played_part(self):
        sheet = findings.fact_sheet(self.collect("case_216"), self.library)
        part = sheet[sheet.index("ad_194 in scope_1169: button") :]
        self.assertIn("from 7.8 s to 12 s", part)
        self.assertNotIn("SAMSUNG presents", part.split("ad_195 in scope_1169: button")[0])


class PlaceholderTest(WriterTest):
    def test_a_placeholder_is_not_a_finding(self):
        found = self.collect("case_454")
        test = {"varied": ["phone color"], "held_fixed": ["caption"], "finding": "x"}
        with self.assertRaisesRegex(ClaudeError, "not a complete text"):
            writer.read_answer({**EMPTY, "finished_test": [test]}, found, findings.fact_sheet(found, self.library))


class ImagesTest(WriterTest):
    def test_the_writer_sees_both_arms_if_the_picture_changed(self):
        content = writer.arm_images(self.collect("case_454"))
        self.assertEqual([part.source.rsplit("/")[-1][:7] for part in content if not isinstance(part, str)], ["iphone-", "android"])
        self.assertEqual(writer.arm_images(self.collect("case_640")), [])  # only the caption changed
        frames = [part for part in writer.arm_images(self.collect("case_536")) if not isinstance(part, str)]
        self.assertTrue(all(20.7 <= frame.timestamp_s <= 25.8 for frame in frames))


class RetryTest(WriterTest):
    BAD = {**EMPTY, "rationale": "Fund it, because one order costs exactly $1,234.56."}

    def test_corrections_then_a_plain_text(self):
        found = self.collect("case_50")
        claude = FakeClaude(self.BAD, EMPTY)
        self.assertIsNone(writer.explain(claude, found, self.library, lambda call: None).problem)
        self.assertIn("$1,234.56", claude.messages[1])
        result = writer.explain(FakeClaude(self.BAD, self.BAD, self.BAD), found, self.library, lambda call: None)
        self.assertIn("$1,234.56", result.problem)
        self.assertIn("ad_01 in New York City", result.rationale)
        self.assertTrue(result.evidence)


if __name__ == "__main__":
    unittest.main()
