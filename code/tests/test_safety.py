"""Saved files survive a stop halfway, and a crash in an analysis is not hidden."""

import io
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from agent import analyses, llm

READING = {"intents": ["breakdown"], "facts": {}, "votes": {}, "reading": "", "filled": []}


class Saving(unittest.TestCase):
    def test_a_stop_halfway_keeps_the_old_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "replies.json"
            llm.dump(path, {"a": 1})
            with mock.patch.object(llm.os, "replace", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
                llm.dump(path, {"a": 2})
            self.assertEqual(llm.load(path, None), {"a": 1})

    def test_a_busy_file_is_tried_again(self):
        with tempfile.TemporaryDirectory() as d:
            path, real, calls = Path(d) / "replies.json", llm.os.replace, []

            def busy_once(a, b):
                calls.append(a)
                if len(calls) == 1:
                    raise PermissionError
                real(a, b)

            with mock.patch.object(llm.os, "replace", busy_once), mock.patch.object(llm.time, "sleep"):
                llm.dump(path, {"a": 1})
            self.assertEqual(llm.load(path, None), {"a": 1})


class Crashes(unittest.TestCase):
    def route(self, error):
        """The route step after the chosen analysis fails with this error and the general one runs."""
        trace = []

        def new_plan():
            p = SimpleNamespace(trace=trace, req={"case_id": "case_x"})
            p.note = lambda what, **kw: trace.append({"check": what, **kw})
            return p

        with mock.patch.dict(analyses.HANDLERS, breakdown=mock.Mock(side_effect=error), general=lambda p: None):
            self.err = io.StringIO()
            with redirect_stderr(self.err):
                analyses.run(new_plan, READING, {})
        return trace[-1]

    def test_a_code_error_is_reported_and_the_client_still_gets_a_plan(self):
        step = self.route(TypeError("bad line"))
        self.assertEqual(step["intent"], "general")
        self.assertIn("breakdown: TypeError", step["code_error"][0])
        self.assertIn("CODE ERROR in case_x", self.err.getvalue())

    def test_a_missing_record_is_not_called_a_code_error(self):
        step = self.route(KeyError("test_ad"))
        self.assertEqual(step["could_not_run"], ["breakdown (KeyError)"])
        self.assertNotIn("code_error", step)
        self.assertEqual(self.err.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
