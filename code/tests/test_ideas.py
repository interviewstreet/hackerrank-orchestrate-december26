"""The creative ideas a model writes: what code refuses, what the critic sends back and what stands in."""

import unittest
from unittest import mock

from tests.fakes import Client
from agent import ideate, text

AD = {
    "ad_id": "ad_1",
    "brand": "Acme",
    "copy": "Meet the Acme kettle. Check stock near you.",
    "button": "Shop Now",
    "shows": "a red kettle",
}


def need(mode="copy", question="Suggest one test.", **kw):
    return {
        "case_id": "case_x",
        "mode": mode,
        "question": question,
        "brief": "Acme sells kettles.",
        "goal": "orders",
        "limit": "return rate <= 10%",
        "ad": AD,
        "write_in": "English",
        **kw,
    }


def idea(**kw):
    return {
        "case_id": "case_x",
        "asked": "open",
        "element": ideate.COPY,
        "line": "Measure your shelf before you order the kettle.",
        "change": "",
        "why": "It may cut returns.",
        "scene": -1,
        **kw,
    }


def reply(*ideas):
    return [{"case_id": "case_x", "options": list(ideas)}]


def verdict(best, problem=""):
    return [{"case_id": "case_x", "best": best, "problem": problem}]


class Checks(unittest.TestCase):
    def refused(self, item, **kw):
        return ideate.problem(item, idea(**kw)) or ""

    def test_a_plain_idea_passes(self):
        self.assertIsNone(ideate.problem(need(), idea()))

    def test_invented_offers_and_figures_are_refused(self):
        self.assertIn("free", self.refused(need(), line="Get a free kettle with your order."))
        self.assertIn("25", self.refused(need(), line="Order one of 25 kettles now."))

    def test_an_offer_the_client_makes_is_allowed(self):
        self.assertIsNone(
            ideate.problem(need(brief="Acme sells kettles with free delivery."), idea(line="Order your kettle with free delivery."))
        )

    def test_a_line_already_in_the_ad_is_refused(self):
        self.assertIn("already", self.refused(need(), line="Check stock near you."))

    def test_the_line_keeps_the_language_of_the_ad(self):
        self.assertIn("language", self.refused(need(), line="Mide tu estante para la tetera"))

    def test_the_question_the_client_asks_must_be_answered(self):
        item = need(question="Should kettle availability lead the ad?")
        self.assertIn("client asks", self.refused(item))
        self.assertIsNone(ideate.problem(item, idea(asked="kettle availability leads the ad")))

    def test_another_brands_claim_is_refused(self):
        item = need(
            "peer",
            elements_allowed=[ideate.COPY],
            peer_ads=[{"ad_id": "ad_9", "brand": "Rival", "copy": "Easy returns and lifetime repairs.", "button": ""}],
        )
        self.assertIn(
            "claim", self.refused(item, source_ad="ad_9", detail="short list", line="Buy a kettle with lifetime repairs and returns.")
        )
        self.assertIn("another brand", self.refused(item, source_ad="ad_9", detail="short list", line="Choose a kettle like Rival sells."))


class Writing(unittest.TestCase):
    def setUp(self):
        for name, value in (("dump", None), ("load", {})):
            p = mock.patch.object(ideate.llm, name, return_value=value)
            p.start()
            self.addCleanup(p.stop)

    def run_with(self, *replies):
        self.client = Client(*replies)
        return ideate.Ideas(self.client, ".").run([(need(), [])], "test").get(ideate.key_of(need()))

    def test_the_critic_picks_among_the_options_code_allows(self):
        got = self.run_with(
            reply(idea(line="Get a free kettle."), idea(), idea(line="Measure your shelf for the Acme kettle.")), verdict(1)
        )
        self.assertEqual(got["line"], "Measure your shelf for the Acme kettle.")
        self.assertEqual(got["chosen_from"], 2)

    def test_the_critic_can_send_ideas_back(self):
        got = self.run_with(
            reply(idea()), verdict(-1, "Say which kettle."), reply(idea(line="Measure your shelf for the Acme kettle.")), verdict(0)
        )
        self.assertEqual(got["line"], "Measure your shelf for the Acme kettle.")
        self.assertIn("Say which kettle.", self.client.asked[2][0]["text"])

    def test_a_refused_idea_is_never_used(self):
        self.assertIsNone(self.run_with(*[reply(idea()), verdict(-1, "Too vague.")] * ideate.TRIES))

    def test_an_outage_leaves_the_stand_in(self):
        self.assertIsNone(self.run_with(ideate.llm.Unavailable("no quota")))
        self.assertEqual(ideate.stand_in(need())["line"], "Check stock near you.")


class FactsFromText(unittest.TestCase):
    def test_a_date_is_the_next_one_after_the_cutoff(self):
        self.assertEqual(text.stated_date("Report by January 31.", "2026-12-10"), "2027-01-31")
        self.assertEqual(text.stated_date("It begins 2026-12-10.", "2026-12-09"), "2026-12-10")
        self.assertIsNone(text.stated_date("No date.", "2026-12-09"))

    def test_language_comes_from_the_words_and_script(self):
        self.assertEqual(
            [text.language(t) for t in ("Check the size of your shoe", "Prueba el proceso para tu tienda", "మీ మొదటి ఆర్డర్")],
            ["English", "Spanish", "Telugu"],
        )
        self.assertEqual(text.language("तुमच्या शहरात", "mr-IN"), "Marathi")


if __name__ == "__main__":
    unittest.main()
