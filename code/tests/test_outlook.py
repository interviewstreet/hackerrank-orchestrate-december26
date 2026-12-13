"""The line that says what would change the plan."""

import unittest
from types import SimpleNamespace

from agent.analyses import outlook


class Record(SimpleNamespace):
    __hash__ = object.__hash__


def ln(ad, outcomes=50, spend=100.0, num=5, den=100, op="<=", lim=10.0, cap=None):
    rate = 100 * num / den if num is not None else None
    ok = None if rate is None else rate <= lim if op == "<=" else rate >= lim
    none = {"count": None, "numerator": None, "settles_on": "2026-05-22"}
    return Record(
        ad_id=ad,
        sid="s",
        scope={"region": "Leeds", "max_spend_usd": None},
        outcomes=outcomes,
        spend=spend,
        num=num,
        den=den,
        rate=rate,
        ok=ok,
        op=op,
        lim=lim,
        cap=cap,
        cpo=spend / outcomes if outcomes else None,
        per_dollar=outcomes / spend if outcomes else None,
        unit_value=None,
        net=None,
        outs=[none],
        secs=[none],
    )


def plan(alloc, elig, left=0, op="<=", lim=10.0, **ask):
    return SimpleNamespace(
        alloc=alloc,
        elig=elig,
        left=left,
        op=op,
        lim=lim,
        why={},
        keep=lambda x: True,
        kind="general",
        ask=ask,
        mx="return rate",
        ev1="order",
        evn="orders",
        funded=lambda: [a for a, _ in alloc],
    )


class Outlook(unittest.TestCase):
    def test_a_waiting_report_says_what_it_must_show(self):
        a, b = ln("ad_1", cap=60), ln("ad_2", outcomes=None)
        self.assertIn(
            "ad_2 could earn money too if its report due May 22 shows at least 8 orders",
            outlook.change_line(plan([(a, 60)], [a, b], 40, minimum_outcomes=8)),
        )

    def test_a_bound_cap_is_named_when_nothing_else_qualifies(self):
        a = ln("ad_1", cap=60)
        self.assertIn(
            "the open $40 could go to ad_1 if a new signed approval raised its $60 cap", outlook.change_line(plan([(a, 60)], [a], 40))
        )

    def test_one_more_failure_is_flagged(self):
        a = ln("ad_1", num=4, den=49)
        self.assertIn(
            "one more result counted in its return rate would make it 5 of 49 (10.20%)", outlook.change_line(plan([(a, 100)], [a]))
        )

    def test_exactly_at_the_limit_still_passes(self):
        self.assertEqual(outlook.tipping_point(ln("ad_1", num=9, den=100))[0], 11)
        self.assertEqual(outlook.tipping_point(ln("ad_1", num=90, den=100, op=">=", lim=80.0))[0], 79)

    def test_a_cheaper_ad_over_the_limit_gets_the_count_it_needs(self):
        a, b = ln("ad_1"), ln("ad_2", outcomes=80, num=13)
        self.assertIn("ad_2 would win money if its return rate fell to 10 of 100 from 13", outlook.change_line(plan([(a, 100)], [a, b])))

    def test_a_small_base_is_called_an_early_read(self):
        a = ln("ad_1", outcomes=7)
        self.assertIn("Ad_1 has only 7 settled results", outlook.change_line(plan([(a, 100)], [a])))

    def test_nothing_funded_adds_nothing(self):
        self.assertEqual(outlook.change_line(plan([], [ln("ad_1")], 100)), "")


if __name__ == "__main__":
    unittest.main()
