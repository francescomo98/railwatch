"""Unit test per il parser RSS MIT Scioperi (inclusi scioperi Generali e anticipo 21:00)."""

from datetime import datetime, timezone
import unittest

from railwatch.sources.mit_strikes import parse_mit_strikes_rss

SAMPLE_MIT_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <item>
      <title>Data inizio: 03/12/2026 - Settore: Generale - Rilevanza: Nazionale - Regione: Italia - Provincia: Tutte</title>
      <description>modalità: INTERA GIORNATA - FERROVIARIO DALLE 21.00 DEL 2/12 ALLE 21.00 DEL 3/12&lt;br/&gt;Data fine: 03/12/2026&lt;br/&gt;Settore: Generale&lt;br/&gt;Rilevanza: Nazionale&lt;br/&gt;Regione: Italia&lt;br/&gt;Provincia: Tutte&lt;br/&gt;Sindacati: USB / COBAS&lt;br/&gt;Categoria interessata: TUTTI I SETTORI</description>
    </item>
    <item>
      <title>Data inizio: 03/12/2026 - Settore: Aereo - Rilevanza: Nazionale - Regione: Italia - Provincia: Tutte</title>
      <description>modalità: 24 ORE&lt;br/&gt;Data fine: 03/12/2026&lt;br/&gt;Settore: Aereo&lt;br/&gt;Rilevanza: Nazionale&lt;br/&gt;Regione: Italia</description>
    </item>
    <item>
      <title>Data inizio: 06/12/2026 - Settore: Ferroviario - Rilevanza: Regionale - Regione: Veneto - Provincia: Tutte</title>
      <description>modalità: 8 ORE DALLE 09.00 ALLE 17.00&lt;br/&gt;Data fine: 06/12/2026&lt;br/&gt;Settore: Ferroviario&lt;br/&gt;Rilevanza: Regionale&lt;br/&gt;Regione: Veneto&lt;br/&gt;Sindacati: ORSA FERROVIE</description>
    </item>
    <item>
      <title>Data inizio: 06/12/2026 - Settore: Ferroviario - Rilevanza: Regionale - Regione: Sicilia - Provincia: Tutte</title>
      <description>modalità: 8 ORE&lt;br/&gt;Data fine: 06/12/2026&lt;br/&gt;Settore: Ferroviario&lt;br/&gt;Rilevanza: Regionale&lt;br/&gt;Regione: Sicilia</description>
    </item>
  </channel>
</rss>
"""


class TestMitStrikes(unittest.TestCase):
    def test_general_rail_strike_and_evening_before_detection(self) -> None:
        # Martedì 02/12/2026 ore 19:30 CET (18:30 UTC) -> sciopero del 03/12 è STARTS_TOMORROW con inizio alle 21:00!
        ref = datetime(2026, 12, 2, 18, 30, tzinfo=timezone.utc)
        strikes = parse_mit_strikes_rss(
            SAMPLE_MIT_RSS, {"regions": ["Veneto"], "lookahead_days": 7}, reference_dt=ref
        )
        # Esclusi Aereo e Sicilia -> restano 2 (Generale Nazionale + Ferroviario Veneto)
        self.assertEqual(len(strikes), 2)

        tomorrow_strike = strikes[0]
        self.assertEqual(tomorrow_strike.timing, "STARTS_TOMORROW")
        self.assertEqual(tomorrow_strike.sector, "Generale")
        self.assertTrue(tomorrow_strike.starts_evening_before)

        upcoming_veneto = strikes[1]
        self.assertEqual(upcoming_veneto.timing, "UPCOMING")
        self.assertEqual(upcoming_veneto.region, "Veneto")
        self.assertFalse(upcoming_veneto.starts_evening_before)


if __name__ == "__main__":
    unittest.main()
