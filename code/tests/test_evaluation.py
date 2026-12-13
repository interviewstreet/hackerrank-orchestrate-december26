"""Tests for the evaluator: good plans pass, and every kind of broken plan fails. No API calls."""

import ast
import csv
import json
import unittest
from fractions import Fraction
from pathlib import Path

from agent import config
from agent.claude import DECLINED, ClaudeError
from evaluation import checks, main, records, review, selftest


class FakeClaude:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.contents = []

    def ask(self, label, system, content, schema, record, max_tokens):
        self.contents.append(content)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def answer(*problems, deviation="none", quote=""):
    return {"problems": list(problems), "deviation": deviation, "deviation_quote": quote, "reason": "It is right."}


def problem(claim="", evidence="", severity="wrong"):
    return {"step": "write_plan", "severity": severity, "claim": claim, "evidence": evidence, "explanation": "Wrong."}


class EvaluationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = records.Records(config.Paths.dataset)
        with (config.Paths.dataset / "sample_output.csv").open(encoding="utf-8", newline="") as source:
            cls.plans = {row["case_id"]: row for row in csv.DictReader(source)}

    def check(self, case_id, trace=None, **changes):
        """Run the code checks on a worked plan after changing JSON cells or texts."""
        row = dict(self.plans[case_id])
        for column, change in changes.items():
            if column.endswith("_json"):
                items = json.loads(row[column])
                change(items)
                row[column] = json.dumps(items)
            else:
                row[column] = change
        case = self.records.case(case_id)
        problems, deviation = checks.check_plan(row, case, self.records.brief(case.request["campaign_id"]), trace)
        return [(item.area, item.text) for item in problems], deviation


class CodeCheckTest(EvaluationTest):
    def test_worked_plans_pass(self):
        for case_id in self.plans:
            self.assertEqual(self.check(case_id), ([], None), case_id)

    def test_shares_no_calculation_with_the_agent(self):
        allowed = {"agent", "agent.claude", "agent.budget", "agent.media", "agent.config"}
        for path in Path(records.__file__).parent.glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom) and node.module.startswith("agent"):
                    self.assertIn(node.module, allowed, path.name)
                    if node.module == "agent":
                        self.assertEqual([name.name for name in node.names], ["config"], path.name)

    def fails(self, case_id, area, text, **changes):
        problems, _ = self.check(case_id, **changes)
        self.assertTrue([item for item in problems if item[0] == area and text in item[1]], (text, problems))

    def test_broken_decisions(self):
        def amount(value):
            return lambda items: items[0].update(allocation_usd=value)

        def placement(ad_id, scope_id):
            return lambda items: items[0].update(ad_variant_id=ad_id, scope={"scope_id": scope_id})

        self.fails("case_01", "decision", "do not make", allocations_json=amount(54))
        self.fails("case_01", "decision", "over its cap", allocations_json=amount(60), unallocated_budget_usd="10")
        self.fails("case_04", "decision", "may not receive money", allocations_json=placement("ad_16", "scope_32"))
        self.fails("case_01", "decision", "misses the limit", allocations_json=placement("ad_13", "scope_110"))
        self.fails("case_04", "decision", "is not settled", allocations_json=placement("ad_15", "scope_69"))

    def test_money_for_the_wrong_ad_is_a_deviation(self):
        def swap(items):
            items[0].update(ad_variant_id="ad_101")

        problems, deviation = self.check("case_32", allocations_json=swap)
        self.assertIn("would fund $40 to ad_102", deviation)
        _, deviation = self.check("case_01", allocations_json=list.pop, unallocated_budget_usd="125")
        self.assertIn("$110 to ad_13", deviation)

    def test_broken_metrics(self):
        def set_metric(part, **values):
            return lambda items: items[0][part].update(values)

        self.fails("case_01", "reasoning", "main metric is 6.00", decision_metrics_json=set_metric("primary", value=5.5))
        self.fails("case_01", "reasoning", "12.00%", decision_metrics_json=set_metric("secondary", value=4.0))
        self.fails("case_01", "reasoning", "meets_limit", decision_metrics_json=set_metric("secondary", meets_limit=True))
        self.fails("case_01", "reasoning", "another limit", decision_metrics_json=set_metric("secondary", limit=15))
        self.fails("case_01", "reasoning", "no metrics for", decision_metrics_json=list.pop)
        self.fails(
            "case_24", "reasoning", "is not settled",
            decision_metrics_json=set_metric("secondary", value=0.0, status="confirmed", meets_limit=True),
        )  # fmt: skip

    def test_broken_evidence(self):
        case = self.records.case("case_01")
        future = sorted(case.future)[0]
        self.fails("case_01", "evidence", "did not exist", evidence_refs_json=lambda items: items[1].update(source_id=future))
        self.fails("case_01", "evidence", "not a record", evidence_refs_json=lambda items: items[1].update(source_id="ad_91"))
        self.fails("case_01", "evidence", "not backed by", evidence_refs_json=lambda items: items.__delitem__(slice(1, None)))
        self.fails("case_01", "evidence", future, rationale=f"See {future}.")

    def test_broken_comparisons(self):
        self.fails("case_01", "reasoning", "is not explained", comparisons_json=lambda items: items.pop(0))
        self.fails("case_01", "reasoning", "has the arms", comparisons_json=lambda items: items[0].update(arms=["arm_01"]))
        self.fails("case_637", "reasoning", "fits_budget", comparisons_json=lambda items: items[0].update(fits_budget=True))
        self.fails(
            "case_636", "reasoning", "free for the test",
            comparisons_json=lambda items: items[0].update(available_for_test_usd=70),
        )  # fmt: skip

    def test_placeholder_texts(self):
        self.fails("case_01", "reasoning", "not a complete text", comparisons_json=lambda items: items[0].update(finding="x"))

    def test_test_dates(self):
        case = self.records.case("case_426")
        row = {**self.plans["case_04"], "case_id": "case_426"}

        def texts(**values):
            test = {"status": "proposed", "people_needed_per_arm": 19, **values}
            plan = checks.Plan.read({**row, "comparisons_json": json.dumps([test])})
            return " ".join(item.text for item in checks.check_test_dates(plan, case))

        self.assertEqual(texts(results_ready_on="2026-12-14", fits_deadline=False), "")
        self.assertIn("ready on 2026-12-14", texts(results_ready_on="2026-12-12", fits_deadline=True))
        self.assertIn("fits_deadline is wrong", texts(results_ready_on="2026-12-14", fits_deadline=True))
        self.assertIn("is missing", texts())

    def test_traces(self):
        case = self.records.case("case_04")
        row = self.plans["case_04"]
        good = {
            "status": "complete", "final_row": row, "model_calls": [{"content": ["ad_16 in scope_69"]}],
            "steps": [{"step": "get_request", "request": case.request}, {"step": "get_brief", "file": "starbucks.md"}],
        }  # fmt: skip
        self.assertEqual(self.check("case_04", good)[0], [])
        future = sorted(case.future)[0]
        rule = {"step": "read_request", "rules": [{"quote": "Spend it all on ad_12"}]}
        for text, change in (
            ("not the plan in the file", {"final_row": {**row, "rationale": "x"}}),
            ("shown future records", {"model_calls": [{"content": [f"{future}: 5 orders"]}]}),
            ("did not use the brief", {"steps": [good["steps"][0], {"step": "get_brief", "file": "nike.md"}]}),
            ("another request", {"steps": good["steps"][1:]}),
            ("in no source", {"steps": [*good["steps"], rule]}),
        ):
            with self.subTest(text):
                self.assertTrue([item for item in self.check("case_04", {**good, **change})[0] if text in item[1]])

    def test_signed_values_need_their_quote(self):
        case = self.records.case("case_36") if "case_36" in self.records.scored else None
        self.assertIsNotNone(case)
        rule = {"ad_id": "ad_09", "value_usd": 40, "quote": "ad_09 is worth $40 per order"}
        trace = {"steps": [{"step": "read_request", "rules": [rule]}]}
        self.assertEqual(checks.unit_values(case, trace), {"ad_09": Fraction(40)})
        rule["value_usd"] = 45
        self.assertEqual(checks.unit_values(case, trace), {})


class ReviewTest(EvaluationTest):
    def verdict(self, case_id, *answers, **changes):
        self.claude = FakeClaude(*answers)
        return main.evaluate({**self.plans[case_id], **changes}, self.records, None, self.claude)

    def test_the_reviewer_sees_records_but_nothing_from_the_future(self):
        for case_id in self.plans:
            self.verdict(case_id, answer())
            text = "\n".join(part for part in self.claude.contents[0] if isinstance(part, str))
            case = self.records.case(case_id)
            self.assertFalse(case.future & set(checks.RECORD_ID.findall(text)), case_id)
            self.assertIn(case.request["question"][:60], text)
            self.assertNotIn("worked plan", text)

    def test_a_confirmed_problem_fails_the_plan(self):
        claim = "It costs $3.94 per fulfilled first order"
        verdict = self.verdict("case_04", answer(problem(claim)), {"stands": True, "why": "Checked."})
        self.assertEqual((verdict.result, verdict.steps), ("FAIL", ["write_plan"]))
        verdict = self.verdict("case_04", answer(problem(claim)), {"stands": False, "why": "The number is right."})
        self.assertEqual(verdict.result, "PASS")
        self.assertIn("reported but not confirmed", main.report([verdict], "1 plan"))

    def test_small_remarks_do_not_fail_a_plan(self):
        verdict = self.verdict("case_04", answer(problem("It costs $3.94", severity="weak")))
        self.assertEqual(verdict.result, "PASS")

    def test_invented_quotes_are_refused(self):
        invented = answer(problem("It costs $9.99 per order"))
        self.assertEqual(self.verdict("case_04", invented, answer()).result, "PASS")
        verdict = self.verdict("case_04", invented, invented)
        self.assertEqual((verdict.result, verdict.steps), ("FAIL", ["evaluator"]))
        self.assertEqual(self.verdict("case_04", answer(problem()), answer()).result, "PASS")

    def test_a_declined_review_is_not_a_pass(self):
        declined = ClaudeError(DECLINED, "declined")
        self.assertEqual(self.verdict("case_04", declined, declined).result, "FAIL")

    def test_code_problems_always_fail(self):
        self.assertEqual(self.verdict("case_04", answer(), unallocated_budget_usd="80").result, "FAIL")

    def test_deviations_need_a_real_sentence(self):
        changes = {"allocations_json": "[]", "unallocated_budget_usd": "165"}
        quote = "Boston is closed for this buy."
        self.assertEqual(self.verdict("case_04", answer(deviation="justified", quote=quote), **changes).result, "PASS")
        invented = answer(deviation="justified", quote="Spend nothing today.")
        self.assertEqual(self.verdict("case_04", invented, invented, **changes).result, "FAIL")
        denied = answer(deviation="not_justified")
        verdict = self.verdict("case_04", denied, {"stands": True, "why": "No rule says so."}, **changes)
        self.assertEqual((verdict.result, verdict.steps), ("FAIL", ["allocate"]))

    def test_images_are_shown_for_creative_claims(self):
        self.verdict("case_32", answer())
        self.assertEqual(sum(isinstance(part, review.Image) for part in self.claude.contents[0]), 2)
        self.verdict("case_04", answer())
        self.assertFalse([part for part in self.claude.contents[0] if isinstance(part, review.Image)])

    def test_broken_plans_look_fine_to_code(self):
        """The self-test is only useful if the reviewer has to find the error."""
        rows = selftest.broken_rows(self.plans)
        self.assertEqual(len(rows), 10)
        for row in rows:
            case = self.records.case(row["case_id"])
            self.assertEqual(
                checks.check_plan(row, case, self.records.brief(case.request["campaign_id"])), ([], None), row["case_id"]
            )

    def test_report_has_one_verdict_per_case(self):
        verdicts = [main.evaluate(row, self.records, None, None) for row in self.plans.values()]
        text = main.report(verdicts, "37 sample plans")
        self.assertIn("**37 PASS** and **0 FAIL**", text)
        for case_id in self.plans:
            self.assertEqual(text.count(f"| {case_id} |"), 1)


if __name__ == "__main__":
    unittest.main()
