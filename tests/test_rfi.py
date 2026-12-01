"""Unit test per il parser RSS RFI Infomobilità e il filtro direttrice Veneto."""

from datetime import datetime, timezone
import unittest

from railwatch.sources.rfi import parse_rfi_feed

RFI_CFG = {
    "regions": ["Veneto"],
    "corridor_keywords": ["Verona", "Vicenza", "Padova", "Venezia", "Alta Velocità"],
    "excluded_branch_keywords": [
        "Belluno", "Calalzo", "Rovigo", "Padova - Calalzo", "Verona - Brennero"
    ],
    "updates_max_age_hours": 24,
}

SAMPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss xmlns:rfi="/content/rfi/it/news-e-media/infomobilita" version="2.0">
  <channel>
    <item>
      <title>Linea Verona - Venezia: circolazione rallentata tra Vicenza e Padova per guasto tecnico</title>
      <link>https://www.rfi.it/item1</link>
      <pubDate>Wed, 02 Dec 2026 05:50:00 +0100</pubDate>
      <rfi:region>Veneto</rfi:region>
    </item>
    <item>
      <title>Linea Padova - Calalzo: circolazione sospesa tra Feltre e Belluno</title>
      <link>https://www.rfi.it/item2</link>
      <pubDate>Wed, 02 Dec 2026 05:40:00 +0100</pubDate>
      <rfi:region>Veneto</rfi:region>
    </item>
    <item>
      <title>Linea Verona - Venezia: circolazione tornata regolare dopo accertamenti</title>
      <link>https://www.rfi.it/item3</link>
      <pubDate>Wed, 02 Dec 2026 05:10:00 +0100</pubDate>
      <rfi:region>Veneto</rfi:region>
    </item>
    <item>
      <title>Linea Roma - Napoli: rallentamenti</title>
      <link>https://www.rfi.it/item4</link>
      <pubDate>Wed, 02 Dec 2026 05:30:00 +0100</pubDate>
      <rfi:region>Lazio</rfi:region>
    </item>
    <item>
      <title>Linea Verona - Venezia: vecchio guasto di tre giorni fa</title>
      <link>https://www.rfi.it/item5</link>
      <pubDate>Sat, 28 Nov 2026 10:00:00 +0100</pubDate>
      <rfi:region>Veneto</rfi:region>
    </item>
  </channel>
</rss>
"""


class TestRfiParser(unittest.TestCase):
    def test_region_corridor_and_age_filters(self) -> None:
        ref = datetime(2026, 12, 2, 5, 10, tzinfo=timezone.utc)  # 06:10 CET
        items = parse_rfi_feed(SAMPLE_XML, "update", RFI_CFG, reference_dt=ref)
        # Lazio e il vecchio guasto di 3 giorni fa devono essere esclusi -> restano 3 item Veneto
        self.assertEqual(len(items), 3)

        by_link = {it.link: it for it in items}
        # Item 1: direttrice Verona-Venezia, guasto -> CRITICAL + corridor relevant
        self.assertTrue(by_link["https://www.rfi.it/item1"].is_corridor_relevant)
        self.assertEqual(by_link["https://www.rfi.it/item1"].severity, "CRITICAL")

        # Item 2: ramo secondario Padova - Calalzo / Belluno -> presente in Veneto ma NON corridor relevant
        self.assertFalse(by_link["https://www.rfi.it/item2"].is_corridor_relevant)
        self.assertEqual(by_link["https://www.rfi.it/item2"].severity, "CRITICAL")

        # Item 3: tornata regolare -> RESOLVED + corridor relevant
        self.assertTrue(by_link["https://www.rfi.it/item3"].is_corridor_relevant)
        self.assertEqual(by_link["https://www.rfi.it/item3"].severity, "RESOLVED")


if __name__ == "__main__":
    unittest.main()
