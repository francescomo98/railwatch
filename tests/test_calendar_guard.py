"""Unit test per il filtro calendario (festività italiane, patrono e periodi UNIPD)."""

from copy import deepcopy
from datetime import date, datetime, timezone
import unittest

from railwatch.calendar_guard import (
    easter_sunday,
    is_travel_day,
    italian_national_holidays,
    should_run_for_calendar,
)
from railwatch.config import load_config


class TestCalendarGuard(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = load_config()["calendar"]

    def test_easter_sunday_known_years(self) -> None:
        self.assertEqual(easter_sunday(2026), date(2026, 4, 5))
        self.assertEqual(easter_sunday(2027), date(2027, 3, 28))
        self.assertEqual(easter_sunday(2028), date(2028, 4, 16))

    def test_italian_holidays_include_easter_monday_and_republic_day(self) -> None:
        h2027 = italian_national_holidays(2027)
        self.assertIn(date(2027, 3, 29), h2027)  # Pasquetta 2027
        self.assertIn(date(2027, 6, 2), h2027)   # Festa della Repubblica
        self.assertIn(date(2027, 12, 8), h2027)  # Immacolata

    def test_immacolata_evening_runs_for_next_lecture_day(self) -> None:
        # Martedì 08/12/2026 è festivo (Immacolata), ma mercoledì 09/12 c'è lezione
        ok_morn, _ = should_run_for_calendar(
            "morning", self.cfg, datetime(2026, 12, 8, 5, 7, tzinfo=timezone.utc)
        )
        ok_eve, _ = should_run_for_calendar(
            "evening_strikes", self.cfg, datetime(2026, 12, 8, 18, 32, tzinfo=timezone.utc)
        )
        self.assertFalse(ok_morn)
        self.assertTrue(ok_eve)

    def test_christmas_break_boundaries(self) -> None:
        # Mercoledì 23/12 mattina -> attivo; sera 23/12 (controlla 24/12) -> saltato
        ok_23_morn, _ = should_run_for_calendar(
            "morning", self.cfg, datetime(2026, 12, 23, 5, 7, tzinfo=timezone.utc)
        )
        ok_23_eve, _ = should_run_for_calendar(
            "evening_strikes", self.cfg, datetime(2026, 12, 23, 18, 32, tzinfo=timezone.utc)
        )
        self.assertTrue(ok_23_morn)
        self.assertFalse(ok_23_eve)

        # Mercoledì 30/12 -> saltato
        ok_30_morn, _ = should_run_for_calendar(
            "morning", self.cfg, datetime(2026, 12, 30, 5, 7, tzinfo=timezone.utc)
        )
        self.assertFalse(ok_30_morn)

        # Sera Epifania 06/01/2027 (controlla giovedì 07/01 ripresa lezioni) -> attivo
        ok_06_morn, _ = should_run_for_calendar(
            "morning", self.cfg, datetime(2027, 1, 6, 5, 7, tzinfo=timezone.utc)
        )
        ok_06_eve, _ = should_run_for_calendar(
            "evening_strikes", self.cfg, datetime(2027, 1, 6, 18, 32, tzinfo=timezone.utc)
        )
        self.assertFalse(ok_06_morn)
        self.assertTrue(ok_06_eve)

    def test_between_semesters_skipped_unless_extra_active_date(self) -> None:
        # Mercoledì 03/02/2027 è in sessione esami (fuori dai due semestri)
        ok_default, _ = is_travel_day(date(2027, 2, 3), self.cfg)
        self.assertFalse(ok_default)

        # Con extra_active_dates (es. giorno d'esame), diventa attivo anche la sera prima
        custom = deepcopy(self.cfg)
        custom["extra_active_dates"] = [{"date": "2027-02-03", "name": "Appello esame"}]
        ok_morn, _ = should_run_for_calendar(
            "morning", custom, datetime(2027, 2, 3, 5, 7, tzinfo=timezone.utc)
        )
        ok_eve_before, _ = should_run_for_calendar(
            "evening_strikes", custom, datetime(2027, 2, 2, 18, 32, tzinfo=timezone.utc)
        )
        self.assertTrue(ok_morn)
        self.assertTrue(ok_eve_before)

    def test_second_semester_holidays_and_easter_and_padova_patron(self) -> None:
        # Mercoledì 24/02/2027 -> attivo (2° semestre)
        self.assertTrue(is_travel_day(date(2027, 2, 24), self.cfg)[0])
        # Vacanze di Pasqua UNIPD (26-30 marzo 2027) -> saltate
        self.assertFalse(is_travel_day(date(2027, 3, 26), self.cfg)[0])
        self.assertFalse(is_travel_day(date(2027, 3, 30), self.cfg)[0])
        # Mercoledì 31/03/2027 ripresa -> attivo (e martedì 30 sera attivo per il 31)
        self.assertTrue(
            should_run_for_calendar(
                "evening_strikes", self.cfg, datetime(2027, 3, 30, 17, 32, tzinfo=timezone.utc)
            )[0]
        )
        # Festa Giustinianea 26/04/2027 -> saltata
        self.assertFalse(is_travel_day(date(2027, 4, 26), self.cfg)[0])
        # Mercoledì 02/06/2027 (Festa della Repubblica dentro il 2° semestre) -> saltata
        self.assertFalse(is_travel_day(date(2027, 6, 2), self.cfg)[0])
        self.assertFalse(
            should_run_for_calendar(
                "evening_strikes", self.cfg, datetime(2027, 6, 1, 17, 32, tzinfo=timezone.utc)
            )[0]
        )
        # Sant'Antonio 13 giugno -> saltato anche se si allungasse il semestre
        extended = deepcopy(self.cfg)
        extended["active_periods"] = [{"start": "2027-02-22", "end": "2027-06-30", "name": "Test"}]
        ok_patron, reason_patron = is_travel_day(date(2027, 6, 13), extended)
        self.assertFalse(ok_patron)
        self.assertIn("Sant'Antonio", reason_patron)

    def test_snapshot_and_disabled_calendar_bypass_filter(self) -> None:
        ok_snap, _ = should_run_for_calendar(
            "snapshot", self.cfg, datetime(2026, 12, 25, 10, 0, tzinfo=timezone.utc)
        )
        self.assertTrue(ok_snap)

        disabled = deepcopy(self.cfg)
        disabled["enabled"] = False
        self.assertTrue(is_travel_day(date(2026, 12, 25), disabled)[0])


if __name__ == "__main__":
    unittest.main()
