"""Unit test per gestione CET/CEST Europe/Rome e schedule guard anti-doppio-invio."""

from datetime import datetime, timezone
import unittest

from railwatch.tz import should_run_now, to_rome

SCHEDULE_CFG = {
    "morning_days": ["wed", "thu"],
    "morning_hour": 6,
    "evening_strike_days": ["tue", "wed"],
    "evening_strike_hour": 19,
}


class TestTimezoneAndSchedule(unittest.TestCase):
    def test_winter_cet_double_cron_only_runs_once(self) -> None:
        # Mercoledì 02 Dicembre 2026 (Inverno, CET = UTC+1)
        # Cron 04:05 UTC -> 05:05 Roma (SKIP)
        ok_early, _ = should_run_now(
            "morning", SCHEDULE_CFG, datetime(2026, 12, 2, 4, 5, tzinfo=timezone.utc)
        )
        # Cron 05:05 UTC -> 06:05 Roma (RUN)
        ok_exact, _ = should_run_now(
            "morning", SCHEDULE_CFG, datetime(2026, 12, 2, 5, 5, tzinfo=timezone.utc)
        )
        self.assertFalse(ok_early)
        self.assertTrue(ok_exact)

    def test_summer_cest_double_cron_only_runs_once(self) -> None:
        # Giovedì 16 Luglio 2026 (Estate, CEST = UTC+2)
        # Cron 04:05 UTC -> 06:05 Roma (RUN)
        ok_exact, _ = should_run_now(
            "morning", SCHEDULE_CFG, datetime(2026, 7, 16, 4, 5, tzinfo=timezone.utc)
        )
        # Cron 05:05 UTC -> 07:05 Roma (SKIP)
        ok_late, _ = should_run_now(
            "morning", SCHEDULE_CFG, datetime(2026, 7, 16, 5, 5, tzinfo=timezone.utc)
        )
        self.assertTrue(ok_exact)
        self.assertFalse(ok_late)

    def test_wrong_weekday_skipped(self) -> None:
        # Martedì 01 Dicembre 2026 ore 06:05 Roma -> morning deve saltare, evening 19:30 deve girare
        ok_morn, _ = should_run_now(
            "morning", SCHEDULE_CFG, datetime(2026, 12, 1, 5, 5, tzinfo=timezone.utc)
        )
        ok_eve, _ = should_run_now(
            "evening_strikes", SCHEDULE_CFG, datetime(2026, 12, 1, 18, 30, tzinfo=timezone.utc)
        )
        self.assertFalse(ok_morn)
        self.assertTrue(ok_eve)

    def test_eu_dst_transition_boundaries(self) -> None:
        # Ultima domenica di marzo 2026 è 29 marzo (00:59 UTC -> 01:59 CET, 01:01 UTC -> 03:01 CEST)
        before_spring = to_rome(datetime(2026, 3, 29, 0, 59, tzinfo=timezone.utc))
        after_spring = to_rome(datetime(2026, 3, 29, 1, 1, tzinfo=timezone.utc))
        self.assertEqual(before_spring.hour, 1)
        self.assertEqual(after_spring.hour, 3)

        # Ultima domenica di ottobre 2026 è 25 ottobre (00:59 UTC -> 02:59 CEST, 01:01 UTC -> 02:01 CET)
        before_fall = to_rome(datetime(2026, 10, 25, 0, 59, tzinfo=timezone.utc))
        after_fall = to_rome(datetime(2026, 10, 25, 1, 1, tzinfo=timezone.utc))
        self.assertEqual(before_fall.utcoffset().total_seconds(), 7200)
        self.assertEqual(after_fall.utcoffset().total_seconds(), 3600)


if __name__ == "__main__":
    unittest.main()
