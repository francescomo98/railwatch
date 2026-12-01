"""Unit test per aggregatore alert, formatter compatto Telegram e silenziamento."""

from datetime import datetime, timezone
import unittest

from railwatch.models import RfiItem, RouteSnapshot, SourceStatus, StrikeItem, TrainInfo
from railwatch.notifiers.formatter import format_telegram_message
from railwatch.report import evaluate_report

BASE_CFG = {
    "profile_name": "Verona PN ⇄ Padova",
    "notifications": {"dashboard_url": "https://example.github.io/railwatch/"},
}


def _ok_sources():
    return [
        SourceStatus("viaggiatreno_outbound", True, 120, None, 10),
        SourceStatus("rfi", True, 200, None, 2),
        SourceStatus("mit_strikes", True, 180, None, 1),
    ]


def _ok_route():
    t3483 = TrainInfo(
        train_number=3483,
        category="REG",
        destination="VENEZIA S.LUCIA",
        scheduled_departure="06:54",
        delay_min=None,
        platform_planned="3",
        platform_actual="",
        status="SCHEDULED",
        origin_station_id="S02430",
        is_target=True,
        status_label="Programmato",
    )
    return RouteSnapshot(
        route_id="outbound",
        name="Andata: Verona Porta Nuova → Padova",
        origin_station_id="S02430",
        origin_station_name="VERONA PORTA NUOVA",
        target_station_id="S02581",
        target_station_name="PADOVA",
        target_departure_time="06:54",
        target_train_numbers=[3483],
        delay_warn_min=5,
        delay_alert_min=15,
        status="OK",
        target_train=t3483,
        corridor_trains=[t3483],
    )


class TestFormatterAndAlerts(unittest.TestCase):
    def test_morning_alert_only_silent_when_all_ok(self) -> None:
        rep = evaluate_report(
            cfg=BASE_CFG,
            outbound=_ok_route(),
            return_route=None,
            rfi_items=[],
            strike_items=[],
            sources=_ok_sources(),
            generated_dt=datetime(2026, 12, 2, 5, 30, tzinfo=timezone.utc),
        )
        self.assertEqual(rep.overall_status, "OK")
        self.assertFalse(rep.has_morning_alert)
        # Riepilogo 06:10 viene sempre inviato
        self.assertIsNotNone(format_telegram_message(rep, "morning"))
        # Check 06:30 resta silenzioso
        self.assertIsNone(format_telegram_message(rep, "morning_alert_only"))
        # Promemoria serale resta silenzioso se non ci sono scioperi domani
        self.assertIsNone(format_telegram_message(rep, "evening_strikes", True))

    def test_source_offline_triggers_safety_alert(self) -> None:
        sources = _ok_sources()
        sources[1] = SourceStatus("rfi", False, 15000, "Timeout RFI", 0)
        rep = evaluate_report(
            cfg=BASE_CFG,
            outbound=_ok_route(),
            return_route=None,
            rfi_items=[],
            strike_items=[],
            sources=sources,
            generated_dt=datetime(2026, 12, 2, 5, 30, tzinfo=timezone.utc),
        )
        self.assertEqual(rep.overall_status, "ALERT")
        self.assertTrue(rep.has_morning_alert)
        msg = format_telegram_message(rep, "morning_alert_only")
        self.assertIsNotNone(msg)
        assert msg is not None
        self.assertIn("Fonte RFI non raggiungibile", msg)

    def test_rfi_secondary_branch_does_not_trigger_corridor_alert(self) -> None:
        branch_alert = RfiItem(
            title="Linea Padova - Calalzo: sospesa a Belluno",
            link="https://rfi.it/x",
            published_at="2026-12-02T06:00:00+01:00",
            region="Veneto",
            feed_type="update",
            severity="CRITICAL",
            is_corridor_relevant=False,
        )
        rep = evaluate_report(
            cfg=BASE_CFG,
            outbound=_ok_route(),
            return_route=None,
            rfi_items=[branch_alert],
            strike_items=[],
            sources=_ok_sources(),
            generated_dt=datetime(2026, 12, 2, 5, 30, tzinfo=timezone.utc),
        )
        self.assertFalse(rep.has_morning_alert)
        self.assertEqual(len(rep.rfi_corridor_alerts), 0)
        self.assertEqual(len(rep.rfi_region_alerts), 1)

    def test_evening_strike_message_when_strike_tomorrow(self) -> None:
        strike = StrikeItem(
            title="Sciopero Generale",
            start_date="2026-12-03",
            end_date="2026-12-03",
            sector="Generale",
            relevance="Nazionale",
            region="Italia",
            province="Tutte",
            modality="FERROVIARIO DALLE 21.00 DEL 2/12 ALLE 21.00 DEL 3/12",
            unions="USB",
            category="TUTTI",
            timing="STARTS_TOMORROW",
            starts_evening_before=True,
        )
        rep = evaluate_report(
            cfg=BASE_CFG,
            outbound=_ok_route(),
            return_route=None,
            rfi_items=[],
            strike_items=[strike],
            sources=_ok_sources(),
            generated_dt=datetime(2026, 12, 2, 18, 30, tzinfo=timezone.utc),
        )
        self.assertTrue(rep.has_tomorrow_strike)
        msg = format_telegram_message(rep, "evening_strikes", True)
        self.assertIsNotNone(msg)
        assert msg is not None
        self.assertIn("21:00", msg)
        self.assertIn("Promemoria Sciopero", msg)


if __name__ == "__main__":
    unittest.main()
