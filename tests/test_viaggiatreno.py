"""Unit test per il connettore e classificatore ViaggiaTreno."""

from datetime import datetime, timezone
import unittest

from railwatch.sources.viaggiatreno import (
    build_route_snapshot,
    format_viaggiatreno_date,
)

ROUTE_CFG = {
    "id": "outbound",
    "name": "Andata: Verona Porta Nuova → Padova",
    "origin_station_id": "S02430",
    "origin_station_name": "VERONA PORTA NUOVA",
    "target_station_id": "S02581",
    "target_station_name": "PADOVA",
    "destination_filters": ["PADOVA", "VENEZIA", "TRIESTE", "UDINE"],
    "target_train_numbers": [3483],
    "target_departure_time": "06:54",
    "preceding_trains_count": 2,
    "following_trains_count": 1,
    "delay_warn_min": 5,
    "delay_alert_min": 15,
}


class TestViaggiaTreno(unittest.TestCase):
    def test_date_format_locale_independent(self) -> None:
        dt = datetime(2026, 12, 2, 5, 10, 0, tzinfo=timezone.utc)
        self.assertEqual(
            format_viaggiatreno_date(dt), "Wed Dec 02 2026 05:10:00 GMT+0000"
        )

    def test_target_train_and_adjacent_selection_with_null_delay(self) -> None:
        raw = [
            {"numeroTreno": 16616, "categoria": "REG", "destinazione": "BOLZANO", "compOrarioPartenza": "06:27", "ritardo": 20, "provvedimento": 0},
            {"numeroTreno": 3479, "categoria": "REG", "destinazione": "VENEZIA S.LUCIA", "compOrarioPartenza": "06:22", "ritardo": 0, "provvedimento": 0},
            {"numeroTreno": 16277, "categoria": "REG", "destinazione": "VENEZIA S.LUCIA", "compOrarioPartenza": "06:34", "ritardo": 7, "provvedimento": 0},
            {"numeroTreno": 3483, "categoria": "REG", "destinazione": "VENEZIA S.LUCIA", "compOrarioPartenza": "06:54", "ritardo": None, "provvedimento": 0, "binarioProgrammatoPartenzaDescrizione": "3"},
            {"numeroTreno": 17181, "categoria": "REG", "destinazione": "VENEZIA S.LUCIA", "compOrarioPartenza": "07:06", "ritardo": None, "provvedimento": 0},
            {"numeroTreno": 16017, "categoria": "REG", "destinazione": "VENEZIA S.LUCIA", "compOrarioPartenza": "07:22", "ritardo": None, "provvedimento": 0},
        ]

        snap = build_route_snapshot(ROUTE_CFG, raw)
        # Bolzano deve essere escluso
        self.assertEqual([t.train_number for t in snap.corridor_trains], [3479, 16277, 3483, 17181, 16017])
        self.assertIsNotNone(snap.target_train)
        assert snap.target_train is not None
        self.assertEqual(snap.target_train.train_number, 3483)
        self.assertEqual(snap.target_train.status, "SCHEDULED")
        self.assertEqual([t.train_number for t in snap.preceding_trains], [3479, 16277])
        self.assertEqual([t.train_number for t in snap.following_trains], [17181])
        # Il 16277 ha +7 min (>= 5 min) -> stato tratta WARN
        self.assertEqual(snap.status, "WARN")
        self.assertEqual(snap.delayed_count, 1)
        self.assertEqual(snap.max_delay_min, 7)

    def test_cancelled_target_triggers_alert(self) -> None:
        raw = [
            {"numeroTreno": 3483, "categoria": "REG", "destinazione": "VENEZIA S.LUCIA", "compOrarioPartenza": "06:54", "ritardo": None, "provvedimento": 1},
        ]
        snap = build_route_snapshot(ROUTE_CFG, raw)
        self.assertEqual(snap.status, "ALERT")
        self.assertEqual(snap.cancelled_count, 1)
        assert snap.target_train is not None
        self.assertEqual(snap.target_train.status, "CANCELLED")

    def test_severe_delay_triggers_alert(self) -> None:
        raw = [
            {"numeroTreno": 3483, "categoria": "REG", "destinazione": "VENEZIA S.LUCIA", "compOrarioPartenza": "06:54", "ritardo": 18, "provvedimento": 0},
        ]
        snap = build_route_snapshot(ROUTE_CFG, raw)
        self.assertEqual(snap.status, "ALERT")
        assert snap.target_train is not None
        self.assertEqual(snap.target_train.status, "SEVERE_DELAY")


if __name__ == "__main__":
    unittest.main()
