from datetime import date, datetime, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

import scripts.generate_site as generate_site
import scripts.market_snapshot as market_snapshot
import scripts.update_market_data as update_market_data

ATTRIBUTION_TEXT = (
    "2010/07/18–2014/09/16 的 BTC 價格採用 Coin Metrics 美元參考價"
    "（CC BY-NC 4.0，僅供非商業研究展示，不代表當時實際成交價）"
)


class FullRebuildMaxPeriodTest(unittest.TestCase):
    def test_full_rebuild_downloads_period_max(self) -> None:
        calls: list[dict] = []

        def fake_download(symbol, period, retries, start=None, end=None):
            calls.append({"symbol": symbol, "period": period, "start": start, "end": end})
            return pd.DataFrame(
                {
                    "Open": [100.0],
                    "High": [105.0],
                    "Low": [99.0],
                    "Close": [104.0],
                    "Adj Close": [104.0],
                    "Volume": [1000.0],
                },
                index=pd.to_datetime(["2000-01-04"]),
            )

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(update_market_data, "_download_market_history", side_effect=fake_download):
                update_market_data.refresh_market_history(
                    "2330.TW", cache_dir=Path(tmpdir), full_rebuild=True
                )

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["period"], "max")
        self.assertIsNone(calls[0]["start"])


class TwEtfZeroVolumeCleanerTest(unittest.TestCase):
    def test_drops_leading_zero_volume_and_non_trading_day_padding_preserves_valid_sessions(self) -> None:
        df = pd.DataFrame(
            {
                "Open":      [25.0, 25.5, 14.0, 14.1, 14.1, 14.5, 47.16, 47.16],
                "High":      [25.0, 25.5, 14.5, 14.1, 14.1, 14.5, 47.16, 47.16],
                "Low":       [25.0, 25.5, 13.8, 14.1, 14.1, 14.5, 47.16, 47.16],
                "Close":     [25.0, 25.5, 14.1, 14.1, 14.1, 14.5, 47.16, 47.16],
                "Adj Close": [10.0, 10.2, 6.0,  6.0,  6.0,  6.2,  47.16, 47.16],
                "Volume":    [0.0,  0.0,  156.0, 0.0, 0.0,  0.0,  0.0,   5000.0],
            },
            index=pd.to_datetime([
                "2008-01-02",  # leading zero-vol -> DROP
                "2009-01-02",  # leading zero-vol -> DROP
                "2009-01-05",  # first positive vol -> KEEP
                "2017-02-18",  # Saturday flat zero-vol -> DROP
                "2026-07-10",  # TW_SPECIAL_CLOSURES typhoon flat zero-vol -> DROP
                "2024-01-15",  # real TWSE session (Yahoo vol=0 glitch) -> KEEP
                "2025-06-12",  # real TWSE session (split suspension) -> KEEP
                "2026-10-23",  # real TWSE session (Yahoo vol=0 on ETFs) -> KEEP
            ]),
        )

        cleaned = update_market_data.clean_tw_etf_zero_volume("0056.TW", df)
        self.assertEqual(
            [d.date().isoformat() for d in cleaned.index],
            ["2009-01-05", "2024-01-15", "2025-06-12", "2026-10-23"],
        )

    def test_leaves_non_tw_etf_symbols_untouched(self) -> None:
        df = pd.DataFrame(
            {
                "Open": [10.0, 11.0],
                "High": [10.0, 11.0],
                "Low": [10.0, 11.0],
                "Close": [10.0, 11.0],
                "Adj Close": [10.0, 11.0],
                "Volume": [0.0, 100.0],
            },
            index=pd.to_datetime(["2008-01-02", "2008-01-03"]),
        )
        cleaned = update_market_data.clean_tw_etf_zero_volume("QQQ", df)
        self.assertEqual(len(cleaned), 2)


class CoinMetricsBtcSpliceTest(unittest.TestCase):
    def test_parse_strictly_starts_2010_07_18_and_ends_2014_09_16(self) -> None:
        from scripts.btc_coinmetrics import COINMETRICS_SOURCE, parse_coinmetrics_btc_csv

        csv_text = (
            "time,AdrActCnt,PriceUSD\n"
            "2009-01-03,1,\n"
            "2010-07-17,100,0.05\n"
            "2010-07-18,200,0.08584\n"
            "2014-09-16,150000,464.1777545\n"
            "2014-09-17,160000,456.3398913\n"
        )
        parsed = parse_coinmetrics_btc_csv(csv_text)
        self.assertEqual(
            [d.date().isoformat() for d in parsed.index],
            ["2010-07-18", "2014-09-16"],
        )
        self.assertAlmostEqual(float(parsed.loc["2010-07-18", "Close"]), 0.08584)
        self.assertAlmostEqual(float(parsed.loc["2010-07-18", "Adj Close"]), 0.08584)
        self.assertTrue(pd.isna(parsed.loc["2010-07-18", "Volume"]))
        self.assertEqual(parsed.loc["2010-07-18", "Source"], COINMETRICS_SOURCE)

    def test_splice_prepends_coinmetrics_and_keeps_yahoo_from_2014_09_17(self) -> None:
        from scripts.btc_coinmetrics import COINMETRICS_SOURCE, splice_coinmetrics_btc

        cm = pd.DataFrame(
            {
                "Open": [0.08584, 464.18],
                "High": [0.08584, 464.18],
                "Low": [0.08584, 464.18],
                "Close": [0.08584, 464.18],
                "Adj Close": [0.08584, 464.18],
                "Volume": [float("nan"), float("nan")],
                "Source": [COINMETRICS_SOURCE, COINMETRICS_SOURCE],
            },
            index=pd.to_datetime(["2010-07-18", "2014-09-16"]),
        )
        yahoo = pd.DataFrame(
            {
                "Open": [465.86],
                "High": [468.17],
                "Low": [452.42],
                "Close": [457.33],
                "Adj Close": [457.33],
                "Volume": [21056800.0],
            },
            index=pd.to_datetime(["2014-09-17"]),
        )
        spliced = splice_coinmetrics_btc(yahoo, cm)
        self.assertEqual(
            [d.date().isoformat() for d in spliced.index],
            ["2010-07-18", "2014-09-16", "2014-09-17"],
        )
        self.assertEqual(spliced.loc["2010-07-18", "Source"], COINMETRICS_SOURCE)
        self.assertAlmostEqual(float(spliced.loc["2014-09-17", "Close"]), 457.33)
        self.assertTrue(pd.isna(spliced.loc["2014-09-17", "Source"]))


class IncrementalPreservationTest(unittest.TestCase):
    def test_daily_45_day_incremental_refresh_preserves_coinmetrics_and_full_history(self) -> None:
        from scripts.btc_coinmetrics import COINMETRICS_SOURCE

        cached = pd.DataFrame(
            {
                "Open":      [0.08584, 464.18, 465.86, 46000.0],
                "High":      [0.08584, 464.18, 468.17, 47000.0],
                "Low":       [0.08584, 464.18, 452.42, 45500.0],
                "Close":     [0.08584, 464.18, 457.33, 46500.0],
                "Adj Close": [0.08584, 464.18, 457.33, 46500.0],
                "Volume":    [float("nan"), float("nan"), 21056800.0, 1e9],
                "Source":    [COINMETRICS_SOURCE, COINMETRICS_SOURCE, float("nan"), float("nan")],
            },
            index=pd.to_datetime(["2010-07-18", "2014-09-16", "2014-09-17", "2026-12-19"]),
        )
        fresh = pd.DataFrame(
            {
                "Open": [46500.0, 47000.0],
                "High": [47200.0, 47500.0],
                "Low": [46000.0, 46800.0],
                "Close": [47000.0, 47200.0],
                "Adj Close": [47000.0, 47200.0],
                "Volume": [1.1e9, 1.2e9],
            },
            index=pd.to_datetime(["2026-12-19", "2026-12-20"]),
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_dir = Path(tmpdir)
            generate_site.save_cached_history("BTC-USD", cached, cache_dir=cache_dir)
            fixed_now = datetime(2026, 12, 21, 1, 0, tzinfo=timezone.utc)
            with (
                patch.object(update_market_data, "_download_market_history", return_value=fresh),
                patch.object(update_market_data, "datetime") as mock_dt,
            ):
                mock_dt.now.return_value = fixed_now
                result = update_market_data.refresh_market_history(
                    "BTC-USD", cache_dir=cache_dir, full_rebuild=False
                )

            reloaded = generate_site.load_cached_history("BTC-USD", cache_dir=cache_dir)
            self.assertEqual(reloaded.index[0].date(), date(2010, 7, 18))
            self.assertEqual(reloaded.loc["2010-07-18", "Source"], COINMETRICS_SOURCE)
            self.assertEqual(reloaded.loc["2014-09-16", "Source"], COINMETRICS_SOURCE)
            self.assertAlmostEqual(float(reloaded.loc["2014-09-17", "Close"]), 457.33)
            self.assertAlmostEqual(float(reloaded.loc["2026-12-20", "Close"]), 47200.0)
            self.assertEqual(len(result), 5)


class FrontendAttributionTest(unittest.TestCase):
    def test_dca_and_btc_pages_include_coinmetrics_attribution(self) -> None:
        root = Path(__file__).resolve().parents[1]
        dca_md = (root / "docs" / "dca.md").read_text(encoding="utf-8")
        btc_md = (root / "docs" / "market" / "btc.md").read_text(encoding="utf-8")
        self.assertIn(ATTRIBUTION_TEXT, dca_md)
        self.assertIn(ATTRIBUTION_TEXT, btc_md)

    def test_market_snapshot_source_mentions_coinmetrics(self) -> None:
        snap_src = (Path(__file__).resolve().parents[1] / "scripts" / "market_snapshot.py").read_text(encoding="utf-8")
        self.assertIn("Coin Metrics", snap_src)


if __name__ == "__main__":
    unittest.main()
