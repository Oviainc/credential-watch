import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from credential_watch.analyze import (analyze_firm, chase_stage,
                                      dedupe_corpus,
                                      match_exposures)
from credential_watch.model import (CorpusEntry, Reset, WatchEntry,
                                    load_corpus, load_resets,
                                    load_watchlist)
from credential_watch.report import register_dict

TODAY = date(2026, 12, 14)
SAMPLES = Path(__file__).resolve().parent.parent / "samples"

_row = [0]


def watch(**overrides) -> WatchEntry:
    _row[0] += 1
    base = dict(address=f"person{_row[0]}@firm.example",
                firm="Firm", person_name="Person", role="Role",
                status="active", enrolled_date=date(2026, 1, 1),
                source_row=_row[0])
    base.update(overrides)
    return WatchEntry(**base)


def corpus(**overrides) -> CorpusEntry:
    _row[0] += 1
    base = dict(address="person@firm.example", source="Source A",
                first_seen_date=date(2026, 12, 1),
                credential_types=["password"],
                source_row=_row[0], source_file="corpus.csv")
    base.update(overrides)
    return CorpusEntry(**base)


def _write(text: str) -> Path:
    fh = tempfile.NamedTemporaryFile(
        "w", suffix=".csv", delete=False, encoding="utf-8")
    fh.write(text)
    fh.close()
    return Path(fh.name)


WATCH_HEADER = "address,firm,person_name,role,status,enrolled_date\n"
CORPUS_HEADER = "address,source,first_seen_date,credential_type\n"


# --- loading ------------------------------------------------------------------

class LoadingTests(unittest.TestCase):

    def test_load_watchlist_parses_and_normalises(self):
        path = _write(
            WATCH_HEADER
            + " Marie.Tremblay@Firm.example ,Firm,Marie,Dentist,"
              "ACTIVE,2026-01-15\n")
        rows = load_watchlist(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].key, "marie.tremblay@firm.example")
        self.assertEqual(rows[0].status, "active")
        self.assertTrue(rows[0].is_active)
        self.assertEqual(rows[0].enrolled_date, date(2026, 1, 15))

    def test_watchlist_missing_column_raises(self):
        path = _write("address,firm\na@b.example,Firm\n")
        with self.assertRaises(ValueError):
            load_watchlist(path)

    def test_load_corpus_parses(self):
        path = _write(
            CORPUS_HEADER
            + "a@b.example,Source A,2026-11-30,Password_Hash\n")
        rows = load_corpus(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].credential_types, ["password_hash"])
        self.assertEqual(rows[0].first_seen_date, date(2026, 11, 30))
        self.assertEqual(rows[0].source_file, path.name)

    def test_corpus_password_column_refused(self):
        path = _write(
            "address,source,first_seen_date,credential_type,"
            "password\n"
            "a@b.example,Source A,2026-11-30,password, hunter2\n")
        with self.assertRaises(ValueError) as caught:
            load_corpus(path)
        self.assertIn("password", str(caught.exception))
        self.assertIn("refused", str(caught.exception))

    def test_corpus_value_columns_refused(self):
        for column in ("password_value", "password_hash",
                       "plaintext_password", "hash", "secret",
                       "passwd"):
            path = _write(
                CORPUS_HEADER.rstrip("\n") + f",{column}\n"
                "a@b.example,Source A,2026-11-30,password,x\n")
            with self.subTest(column=column):
                with self.assertRaises(ValueError):
                    load_corpus(path)

    def test_corpus_missing_column_raises(self):
        path = _write("address,source\na@b.example,Source A\n")
        with self.assertRaises(ValueError):
            load_corpus(path)

    def test_load_resets_merges_earliest_dates(self):
        path = _write(
            "address,reset_confirmed_date,"
            "second_factor_confirmed_date\n"
            "a@b.example,2026-12-10,\n"
            "A@b.example,2026-12-08,2026-12-09\n")
        resets = load_resets(path)
        self.assertEqual(list(resets), ["a@b.example"])
        merged = resets["a@b.example"]
        self.assertEqual(merged.reset_confirmed_date,
                         date(2026, 12, 8))
        self.assertEqual(merged.second_factor_confirmed_date,
                         date(2026, 12, 9))


# --- duplicate merging -----------------------------------------------------------

class DedupeTests(unittest.TestCase):

    def test_duplicate_rows_merge_once_and_union_types(self):
        entries = [
            corpus(credential_types=["password_hash"]),
            corpus(credential_types=["token"]),
        ]
        merged = dedupe_corpus(entries)
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0].credential_types,
                         ["password_hash", "token"])

    def test_same_source_different_date_stays_two(self):
        entries = [
            corpus(first_seen_date=date(2026, 12, 1)),
            corpus(first_seen_date=date(2026, 12, 5)),
        ]
        self.assertEqual(len(dedupe_corpus(entries)), 2)

    def test_different_source_same_date_stays_two(self):
        entries = [
            corpus(source="Source A"),
            corpus(source="Source B"),
        ]
        self.assertEqual(len(dedupe_corpus(entries)), 2)


# --- matching -----------------------------------------------------------------------

class MatchingTests(unittest.TestCase):

    def test_match_is_case_and_whitespace_insensitive(self):
        entries = [watch(address="Person@Firm.example")]
        hits = [corpus(address=" person@firm.example ")]
        exposures, unmatched = match_exposures(
            entries, hits, {}, TODAY)
        self.assertEqual(len(exposures), 1)
        self.assertEqual(unmatched, [])

    def test_multi_source_exposure_is_escalated(self):
        entries = [watch(address="a@firm.example")]
        hits = [
            corpus(address="a@firm.example", source="Source B",
                   first_seen_date=date(2026, 12, 3)),
            corpus(address="a@firm.example", source="Source A",
                   first_seen_date=date(2026, 12, 1),
                   credential_types=["token"]),
        ]
        exposures, _ = match_exposures(entries, hits, {}, TODAY)
        self.assertEqual(len(exposures), 1)
        exposure = exposures[0]
        self.assertTrue(exposure.multi_source)
        self.assertEqual(exposure.sources, ["Source A", "Source B"])
        self.assertEqual(exposure.first_seen, date(2026, 12, 1))
        self.assertEqual(exposure.credential_types,
                         ["password", "token"])

    def test_single_source_is_not_escalated(self):
        entries = [watch(address="a@firm.example")]
        hits = [corpus(address="a@firm.example")]
        exposures, _ = match_exposures(entries, hits, {}, TODAY)
        self.assertFalse(exposures[0].multi_source)

    def test_unmatched_entries_are_returned(self):
        entries = [watch(address="a@firm.example")]
        hits = [corpus(address="stranger@elsewhere.example")]
        exposures, unmatched = match_exposures(
            entries, hits, {}, TODAY)
        self.assertEqual(exposures, [])
        self.assertEqual(len(unmatched), 1)

    def test_clean_watchlist_produces_zero_exposures(self):
        entries = [watch(address="a@firm.example"),
                   watch(address="b@firm.example")]
        hits = [corpus(address="x@elsewhere.example"),
                corpus(address="y@elsewhere.example")]
        exposures, unmatched = match_exposures(
            entries, hits, {}, TODAY)
        self.assertEqual(exposures, [])
        self.assertEqual(len(unmatched), 2)
        report = analyze_firm("Firm", entries, exposures, TODAY)
        self.assertEqual(report.open_exposures(), [])
        self.assertEqual(report.resets_confirmed(), 0)

    def test_empty_corpus_produces_zero_exposures(self):
        entries = [watch(address="a@firm.example")]
        exposures, unmatched = match_exposures(
            entries, [], {}, TODAY)
        self.assertEqual(exposures, [])
        self.assertEqual(unmatched, [])


# --- chase staging and closure ---------------------------------------------------------

class ChaseTests(unittest.TestCase):

    def test_stage_boundaries(self):
        self.assertEqual(chase_stage(0), (1, "alert"))
        self.assertEqual(chase_stage(2)[0], 1)
        self.assertEqual(chase_stage(3)[0], 2)
        self.assertEqual(chase_stage(6)[0], 2)
        self.assertEqual(chase_stage(7)[0], 3)
        self.assertEqual(chase_stage(13)[0], 3)
        self.assertEqual(chase_stage(14)[0], 4)
        self.assertEqual(chase_stage(120)[0], 4)

    def _exposure(self, resets):
        entries = [watch(address="a@firm.example")]
        hits = [corpus(address="a@firm.example",
                       first_seen_date=date(2026, 12, 1))]
        exposures, _ = match_exposures(entries, hits, resets,
                                       TODAY)
        return exposures[0]

    def test_reset_and_second_factor_close_the_exposure(self):
        reset = Reset(address="a@firm.example",
                      reset_confirmed_date=date(2026, 12, 5),
                      second_factor_confirmed_date=date(2026, 12, 8))
        exposure = self._exposure({"a@firm.example": reset})
        self.assertTrue(exposure.closed)
        self.assertEqual(exposure.close_date, date(2026, 12, 8))
        self.assertEqual(exposure.days_open(), 7)
        self.assertIsNone(exposure.stage())

    def test_reset_without_second_factor_stays_open(self):
        reset = Reset(address="a@firm.example",
                      reset_confirmed_date=date(2026, 12, 5))
        exposure = self._exposure({"a@firm.example": reset})
        self.assertFalse(exposure.closed)
        self.assertTrue(exposure.reset_confirmed)
        self.assertEqual(exposure.days_open(), 13)
        self.assertEqual(exposure.stage(), (3, "escalation"))

    def test_second_factor_without_reset_stays_open(self):
        reset = Reset(address="a@firm.example",
                      second_factor_confirmed_date=date(2026, 12, 8))
        exposure = self._exposure({"a@firm.example": reset})
        self.assertFalse(exposure.closed)
        self.assertFalse(exposure.reset_confirmed)

    def test_days_open_counts_from_first_seen(self):
        exposure = self._exposure({})
        self.assertEqual(exposure.days_open(), 13)
        self.assertEqual(exposure.stage(), (3, "escalation"))


# --- former staff -------------------------------------------------------------------------

class FormerStaffTests(unittest.TestCase):

    def test_former_address_exposure_listed_for_closure(self):
        entries = [watch(address="gone@firm.example",
                         status="former"),
                   watch(address="here@firm.example")]
        hits = [corpus(address="gone@firm.example"),
                corpus(address="here@firm.example")]
        exposures, _ = match_exposures(entries, hits, {}, TODAY)
        report = analyze_firm("Firm", entries, exposures, TODAY)
        former = report.former_staff_exposures()
        self.assertEqual(len(former), 1)
        self.assertEqual(former[0].watch.address,
                         "gone@firm.example")
        self.assertEqual(report.former_count(), 1)

    def test_unrecognised_status_matched_named_not_counted(self):
        entries = [watch(address="a@firm.example",
                         status="on leave")]
        hits = [corpus(address="a@firm.example")]
        exposures, _ = match_exposures(entries, hits, {}, TODAY)
        self.assertEqual(len(exposures), 1)
        report = analyze_firm("Firm", entries, exposures, TODAY)
        self.assertEqual(report.active_count(), 0)
        self.assertEqual(report.former_count(), 0)
        self.assertEqual(len(report.unrecognised_entries()), 1)


# --- sample demo, end to end -----------------------------------------------------------------

class SampleDemoTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.watchlist = load_watchlist(SAMPLES / "watchlist-sample.csv")
        raw = load_corpus(SAMPLES / "corpus-sample.csv")
        cls.rows_read = len(raw)
        cls.corpus = dedupe_corpus(raw)
        cls.resets = load_resets(SAMPLES / "resets-sample.csv")
        cls.exposures, cls.unmatched = match_exposures(
            cls.watchlist, cls.corpus, cls.resets, TODAY)
        cls.reports = {
            firm: analyze_firm(firm, cls.watchlist, cls.exposures,
                               TODAY)
            for firm in {w.firm for w in cls.watchlist}
        }

    def test_corpus_counts(self):
        self.assertEqual(self.rows_read, 11)
        self.assertEqual(len(self.corpus), 10)
        self.assertEqual(
            sum(len(e.entries) for e in self.exposures), 8)
        self.assertEqual(len(self.unmatched), 2)
        self.assertEqual(len(self.exposures), 7)

    def test_clinique_report(self):
        report = self.reports["Clinique Dentaire Lumiere"]
        self.assertEqual(len(report.watchlist), 5)
        self.assertEqual(report.active_count(), 4)
        self.assertEqual(report.former_count(), 1)
        self.assertEqual(len(report.exposures), 4)
        self.assertEqual(len(report.open_exposures()), 4)
        self.assertEqual(len(report.closed_exposures()), 0)
        self.assertEqual(report.resets_confirmed(), 1)
        self.assertEqual(len(report.multi_source_exposures()), 1)
        self.assertEqual(len(report.former_staff_exposures()), 1)

    def test_clinique_headline_exposure(self):
        report = self.reports["Clinique Dentaire Lumiere"]
        by_address = {e.watch.key: e for e in report.exposures}
        marie = by_address["marie.tremblay@cliniquelumiere.example"]
        self.assertTrue(marie.multi_source)
        self.assertEqual(len(marie.entries), 2)
        self.assertEqual(marie.credential_types,
                         ["password", "password_hash", "token"])
        self.assertEqual(marie.first_seen, date(2026, 11, 30))
        self.assertEqual(marie.days_open(), 14)
        self.assertEqual(marie.stage(), (4, "critical"))
        desk = by_address["reception@cliniquelumiere.example"]
        self.assertTrue(desk.reset_confirmed)
        self.assertFalse(desk.closed)
        self.assertEqual(desk.stage(), (2, "chase"))

    def test_rive_sud_report(self):
        report = self.reports["Comptabilite Rive-Sud inc."]
        self.assertEqual(len(report.watchlist), 5)
        self.assertEqual(len(report.exposures), 3)
        self.assertEqual(len(report.open_exposures()), 2)
        self.assertEqual(len(report.closed_exposures()), 1)
        self.assertEqual(report.resets_confirmed(), 1)
        closed = report.closed_exposures()[0]
        self.assertEqual(closed.watch.key,
                         "sylvie.gagnon@comptarivesud.example")
        self.assertEqual(closed.close_date, date(2026, 12, 9))
        self.assertEqual(closed.days_open(), 4)
        by_address = {e.watch.key: e for e in report.exposures}
        paie = by_address["paie@comptarivesud.example"]
        self.assertEqual(paie.stage(), (3, "escalation"))
        self.assertEqual(len(report.former_staff_exposures()), 1)

    def test_register_dict_carries_the_counts(self):
        report = self.reports["Clinique Dentaire Lumiere"]
        data = register_dict(report, TODAY)
        self.assertEqual(data["addresses_under_watch"]["total"], 5)
        self.assertEqual(data["exposures"]["opened"], 4)
        self.assertEqual(data["exposures"]["resets_confirmed"], 1)
        self.assertEqual(
            data["former_staff_exposures"][0]["address"],
            "ancien.employe@cliniquelumiere.example")


if __name__ == "__main__":
    unittest.main()
