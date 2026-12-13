"""Tests for reading the dataset and applying the cutoff. No API calls."""

import sqlite3
import unittest

from agent import config, data

DATASET = config.Paths.dataset


class DatasetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dataset = data.Dataset(DATASET)
        cls.case_ids = [*cls.dataset.scored, *cls.dataset.samples]
        cls.cases = [cls.dataset.case(case_id) for case_id in cls.case_ids]

    def test_request_counts(self):
        self.assertEqual(len(self.dataset.scored), 500)
        self.assertEqual(len(self.dataset.samples), 37)
        self.assertEqual(len(set(self.case_ids)), 537)

    def test_unknown_case_is_an_error(self):
        with self.assertRaises(data.DatasetError):
            self.dataset.case("case_0")

    def test_databases_cannot_be_written(self):
        for name in data.TABLES:
            uri = f"{(DATASET / f'{name}.sqlite').as_uri()}?mode=ro"
            connection = sqlite3.connect(uri, uri=True)
            self.addCleanup(connection.close)
            with self.assertRaises(sqlite3.OperationalError):
                connection.execute(f'DELETE FROM "{name}"')

    def test_every_request_has_scopes_and_deliveries(self):
        for case in self.cases:
            self.assertTrue(case.scopes, case.id)
            self.assertTrue(case.deliveries, case.id)

    def test_records_belong_to_the_case(self):
        for case in self.cases:
            scope_ids = {scope["scope_id"] for scope in case.scopes}
            for item in case.deliveries:
                self.assertIn(item.row["scope_id"], scope_ids)
                for rows in (item.outcomes, item.secondary, item.tests, item.segments):
                    self.assertTrue(all(row["delivery_id"] == item.id for row in rows))
                for limit in item.limits:
                    self.assertEqual(
                        (limit["scope_id"], limit["ad_id"]), (item.row["scope_id"], item.row["ad_id"])
                    )

    def test_peers_are_separate(self):
        for case in self.cases:
            self.assertTrue(all(item.ad["ad_source"] == "campaign" for item in case.deliveries))
            for item in case.peers:
                self.assertEqual(item.ad["ad_source"], "peer")
                self.assertEqual(item.ad["campaign_id"], case.request["campaign_id"])

    def test_no_future_records(self):
        for case in self.cases:
            as_of = case.request["as_of"]
            for item in case.deliveries + case.peers:
                self.assertLessEqual(item.row["delivery_date"], as_of)
                for rows in (item.outcomes, item.secondary, item.limits, item.tests, item.segments):
                    self.assertTrue(all(row["reported_on"] <= as_of for row in rows), case.id)
                self.assertTrue(all(row["effective_on"] <= as_of for row in item.limits), case.id)

    def test_hidden_records_match_a_separate_count(self):
        """Count unusable records with plain SQL and compare with the cutoff filter."""
        connection = sqlite3.connect(":memory:")
        self.addCleanup(connection.close)
        for name in ("case_scopes", "delivery_report", "outcome_reports", "secondary_reports", "ad_limits"):
            connection.execute(f"ATTACH '{DATASET / name}.sqlite' AS db_{name}")
        connection.execute("CREATE TABLE cutoffs (case_id TEXT, as_of TEXT)")
        connection.executemany(
            "INSERT INTO cutoffs VALUES (?, ?)", [(case.id, case.request["as_of"]) for case in self.cases]
        )
        in_case = "JOIN case_scopes s USING (scope_id) JOIN cutoffs c USING (case_id)"
        queries = {
            "outcome_reports": f"outcome_reports r JOIN delivery_report USING (delivery_id) {in_case}"
            " WHERE r.reported_on > as_of",
            "secondary_reports": f"secondary_reports r JOIN delivery_report USING (delivery_id) {in_case}"
            " WHERE r.reported_on > as_of",
            "ad_limits": f"ad_limits r {in_case} WHERE r.reported_on > as_of OR r.effective_on > as_of",
        }
        for table, query in queries.items():
            key = data.TABLES[table]
            expected = {row[0] for row in connection.execute(f"SELECT r.{key} FROM {query}")}
            found = {
                record.source_id
                for case in self.cases
                for record in case.hidden
                if record.table == table and not record.is_peer
            }
            self.assertTrue(expected, table)
            self.assertEqual(found, expected, table)


class CutoffTest(unittest.TestCase):
    def test_dates_on_the_cutoff_are_usable(self):
        row = {"reported_on": "2026-06-05", "effective_on": "2026-06-05"}
        self.assertIsNone(data.hidden_reason("ad_limits", row, "2026-06-05"))

    def test_future_report(self):
        row = {"reported_on": "2026-06-06"}
        self.assertEqual(data.hidden_reason("outcome_reports", row, "2026-06-05"), data.AFTER_CUTOFF)

    def test_published_limit_that_starts_later(self):
        row = {"reported_on": "2026-06-04", "effective_on": "2026-06-06"}
        self.assertEqual(data.hidden_reason("ad_limits", row, "2026-06-05"), data.NOT_IN_FORCE)


class MediaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ads = data.Dataset(DATASET).ads.values()

    def test_all_files_exist(self):
        files = {path for ad in self.ads for path in data.media_files(ad)}
        self.assertEqual(len(files), 88)
        self.assertEqual([path for path in files if not (DATASET / path).is_file()], [])

    def test_ads_without_media(self):
        self.assertEqual(sum(not data.media_files(ad) for ad in self.ads), 8)

    def test_carousel_order(self):
        self.assertEqual(data.media_files({"media_path": "b.jpg\na.jpg\n"}), ["b.jpg", "a.jpg"])


if __name__ == "__main__":
    unittest.main()
