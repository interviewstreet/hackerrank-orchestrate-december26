"""Tests for the whole agent: one case, the CSV, parallel runs and resuming. No API calls."""

import csv
import json
import tempfile
import threading
import unittest
from pathlib import Path

from agent import briefs, config, data, library, output, pipeline, runner, trace
from agent.budget import SpendLimitReached
from agent.claude import API_ERROR, ClaudeError

FACT = "Report this test."


class FakeClaude:
    """Answers every kind of question, and can fail on chosen cases or after some calls."""

    def __init__(self, reading=None, fail=(), allowed=10_000, error=None):
        self.reading = reading or {}
        self.fail = set(fail)
        self.allowed = allowed
        self.error = error or ClaudeError(API_ERROR, "no connection")
        self.labels = []
        self._lock = threading.Lock()

    def ask(self, label, system, content, schema, record, max_tokens, look=1):
        with self._lock:
            if len(self.labels) >= self.allowed:
                raise SpendLimitReached("the limit is reached")
            self.labels.append(label)
        record({"label": label, "cost_usd": 0.01, "response": "{}"})
        if label.split()[-1] in self.fail:
            raise self.error
        if label.startswith("read"):
            return {name: [] for name in schema["required"]} | self.reading
        if label.startswith("judge"):
            return {"problems": [], "result": "fair", "other_changes": []}
        if label.startswith("write"):
            test = {"varied": ["caption"], "held_fixed": ["offer"], "finding": FACT}
            has_test = "FINISHED TEST: none." not in content[0]
            return {name: [] for name in schema["required"]} | {
                "rationale": "A short reason that is still a complete sentence.", "finished_test": [test] if has_test else [],
            }  # fmt: skip
        raise AssertionError(label)


class RunTest(unittest.TestCase):
    CASES = ("case_49", "case_50", "case_412", "case_429", "case_55", "case_68")

    @classmethod
    def setUpClass(cls):
        cls.dataset = data.Dataset(config.Paths.dataset)
        cls.briefs = briefs.Briefs(cls.dataset.folder)
        cls.library = library.Library(cls.dataset.folder)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.lines = []

    def tools(self, claude):
        return pipeline.Tools(self.dataset, self.briefs, self.library, claude)

    def run_all(self, claude, cases=CASES, version="one", workers=4):
        """Like `runner.run_all`, without preparing creatives."""
        run = runner.Run.open(cases, version, False, self.folder)
        return run, runner.run_cases(run, self.tools(claude), self.lines.append, workers)

    def one(self, case_id, claude):
        kept = trace.Trace(case_id, "test", self.folder)
        found, text = pipeline.run_case(case_id, self.tools(claude), kept)
        return found, text, output.build_row(found, text)


class OneCaseTest(RunTest):
    def test_rows_follow_the_format(self):
        for case_id in self.CASES:
            *_, row = self.one(case_id, FakeClaude())
            self.assertEqual(tuple(row), output.COLUMNS)
            self.assertEqual(output.check_row(row, self.dataset.request(case_id)), [], case_id)

    def test_no_money_without_a_reliable_reading(self):
        """A request that Claude cannot read gets no money, even if an ad looks good."""
        declined = ClaudeError("declined", "declined")
        found, text, row = self.one("case_49", FakeClaude(fail=["case_49"], error=declined))
        self.assertTrue(found.plan.held)
        self.assertEqual((row["allocations_json"], row["unallocated_budget_usd"]), ("[]", "150"))
        self.assertIn("could not be read reliably", text.rationale)
        self.assertIn("nothing funded", runner.review_note(found, text))

    def test_conditions_that_do_not_fit_hold_the_money(self):
        """case_49 has no prices per ad, so a whole-block rule cannot apply to it."""
        quote = self.dataset.request("case_49")["question"].split(".")[0]
        rule = {"kind": "whole_block", "quote": quote, "source": "request", "details": []}
        found, _, row = self.one("case_49", FakeClaude({"rules": [rule]}))
        self.assertTrue(found.plan.held)
        self.assertEqual(row["unallocated_budget_usd"], "150")

    def test_open_audits_show_their_bounds(self):
        rule = output.WorstCase(quote="x", source_id="x", ad_id="ad_191", counted=0, unresolved=2, total=100)
        bounds = output._worst_case(rule, self.dataset.request("case_642"))
        self.assertEqual((bounds["best_case_value"], bounds["worst_case_value"]), (0, 2))
        self.assertTrue(bounds["worst_case_meets_limit"])
        self.assertEqual(bounds["additional_tolerated"], 2)


class FormatTest(RunTest):
    SAMPLES = config.Paths.dataset / "sample_output.csv"

    def check_changed(self, change):
        """Check a copy of the worked plans after one change."""
        text = self.SAMPLES.read_text(encoding="utf-8")
        path = self.folder / "copy.csv"
        path.write_bytes(change(text))
        return "; ".join(output.check_file(path, self.dataset.samples))

    def edit_cell(self, column, change):
        header, rows = output.read_rows(self.SAMPLES)
        rows[0][column] = change(rows[0][column])
        path = self.folder / "copy.csv"
        with path.open("w", encoding="utf-8", newline="") as target:
            writer = csv.DictWriter(target, header, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        return "; ".join(output.check_file(path, self.dataset.samples))

    def test_accepts_the_worked_plans(self):
        self.assertEqual(output.check_file(self.SAMPLES, self.dataset.samples), [])

    def test_refuses_broken_files(self):
        for message, change in {
            "header": lambda text: text.replace("case_id", "id", 1).encode(),
            "line endings": lambda text: text.replace("\n", "\r\n").encode(),
            "byte order mark": lambda text: b"\xef\xbb\xbf" + text.encode(),
            "not UTF-8": lambda text: text.encode("utf-16"),
            "no row": lambda text: (text[: text.index("\ncase_02")] + "\n").encode(),
            "not a request": lambda text: text.replace("\ncase_02,", "\ncase_99999,").encode(),
            "twice": lambda text: text.replace("\ncase_02,", "\ncase_01,").encode(),
        }.items():
            with self.subTest(message):
                self.assertIn(message, self.check_changed(change))

    def test_refuses_broken_cells(self):
        for message, column, change in (
            ("not valid JSON", "allocations_json", lambda cell: cell[:-1]),
            ("not valid JSON", "decision_metrics_json", lambda cell: cell.replace("6.0", "NaN", 1)),
            ("list of objects", "comparisons_json", lambda cell: "{}"),
            ("not compact", "evidence_refs_json", lambda cell: cell.replace(":", ": ", 1)),
            ("add up", "allocations_json", lambda cell: cell.replace(":55", ":56")),
            ("add up", "unallocated_budget_usd", lambda cell: "16"),
            ("not a number", "unallocated_budget_usd", lambda cell: "$15"),
            ("secondary is missing or not valid", "decision_metrics_json", lambda cell: cell.replace("false", "null", 1)),
            ("unknown status", "comparisons_json", lambda cell: cell.replace("analyzed", "done")),
            ("decision_rule", "comparisons_json", lambda cell: cell.replace("decision_rule", "rule")),
            ("rationale", "rationale", lambda cell: " "),
        ):
            with self.subTest(message=message, column=column):
                self.assertIn(message, self.edit_cell(column, change))

    def test_text_survives_the_file(self):
        """Quotes, commas and other languages come back unchanged."""
        _, rows = output.read_rows(self.SAMPLES)
        rows[0]["rationale"] = 'Keep “Panchvati”, the "first" line, ¥5 and नाशिक.'
        path = self.folder / "out.csv"
        output.write_csv(path, rows, self.dataset.samples)
        self.assertEqual(output.read_rows(path)[1], rows)

    def test_a_bad_row_never_reaches_the_file(self):
        _, rows = output.read_rows(self.SAMPLES)
        path = self.folder / "out.csv"
        path.write_text("earlier", encoding="utf-8")
        with self.assertRaises(output.OutputError):
            output.write_csv(path, rows[1:], self.dataset.samples)
        self.assertEqual(path.read_text(encoding="utf-8"), "earlier")


class ManyCasesTest(RunTest):
    def test_order_and_traces(self):
        run, rows = self.run_all(FakeClaude())
        self.assertEqual([row["case_id"] for row in rows], list(self.CASES))
        path = self.folder / "out.csv"
        output.write_csv(path, rows, {case_id: self.dataset.request(case_id) for case_id in self.CASES})
        for row in output.read_rows(path)[1]:
            self.assertEqual(run.trace(row["case_id"])["final_row"], row)

    def test_an_interrupted_run_continues_and_keeps_its_cost(self):
        first = FakeClaude(allowed=7)
        with self.assertRaises(runner.RunError):
            self.run_all(first, workers=2)
        [folder] = [path.parent for path in self.folder.glob("*/run.json")]
        done = {path.stem for path in (folder / "traces").glob("*.json") if self.status(path) == "complete"}
        self.assertTrue(0 < len(done) < len(self.CASES))

        second = FakeClaude()
        run, rows = self.run_all(second)
        self.assertEqual(run.folder, folder)
        self.assertTrue(run.was_resumed)
        self.assertEqual(len(rows), len(self.CASES))
        self.assertFalse({label.split()[-1] for label in second.labels} & done)  # finished work is not repeated
        self.assertAlmostEqual(run.cost_usd, 0.01 * (len(first.labels) + len(second.labels)))

    @staticmethod
    def status(path):
        return json.loads(path.read_text(encoding="utf-8"))["status"]

    def test_one_failure_does_not_stop_the_others(self):
        with self.assertRaisesRegex(runner.RunError, "1 of 6 cases"):
            self.run_all(FakeClaude(fail=["case_412"]))
        run, _ = self.run_all(FakeClaude())
        self.assertEqual(run.trace("case_412")["earlier_attempts"][0]["status"], "failed")

    def test_many_failures_stop_the_run(self):
        cases = list(self.dataset.scored)[:30]
        claude = FakeClaude(fail=cases)
        with self.assertRaises(runner.RunError):
            self.run_all(claude, cases, workers=1)
        self.assertLess(len(claude.labels), 10)

    def test_changed_code_starts_a_new_run(self):
        with self.assertRaises(runner.RunError):
            self.run_all(FakeClaude(fail=["case_49"]))
        run, _ = self.run_all(FakeClaude(), version="two")
        self.assertFalse(run.was_resumed)

    def test_whole_command(self):
        target = self.folder / "result.csv"
        run, rows = runner.run_all(
            self.CASES, self.dataset, lambda run: self.tools(FakeClaude()), target,
            report=self.lines.append, folder=self.folder / "runs",
        )  # fmt: skip
        self.assertEqual(run.info["status"], runner.DONE)
        self.assertEqual(output.read_rows(target)[1], rows)
        requests = {case_id: self.dataset.request(case_id) for case_id in self.CASES}
        self.assertEqual(output.check_file(target, requests), [])


if __name__ == "__main__":
    unittest.main()
