from datetime import datetime
import unittest

from scripts.market_watch import active_run, stale_markets, within_trial


class WatchTests(unittest.TestCase):
    now = datetime.fromisoformat("2026-12-09T07:00:00+00:00")

    def snapshot(self, **updates):
        by_key = {"btc": "2026-12-08", "eth": "2026-12-08", "taiex": "2026-12-09",
                  "tw0050": "2026-12-09", "sp500": "2026-12-08", "qqq": "2026-12-08"}
        by_key.update(updates)
        return {"generated_at": self.now.isoformat(), "assets": {
            key: {"latest_date": value} for key, value in by_key.items()
        }}

    def test_fresh_data_does_not_trigger(self):
        self.assertEqual(stale_markets(self.snapshot(), self.now), [])

    def test_stale_compares_session_not_generation_timestamp(self):
        stale = stale_markets(self.snapshot(btc="2026-12-07", qqq=None), self.now)
        self.assertEqual([m[0] for m in stale], ["btc", "qqq"])

    def test_recent_cutoff_gives_primary_run_grace(self):
        now = datetime.fromisoformat("2026-12-09T05:50:00+00:00")
        self.assertEqual(stale_markets(self.snapshot(taiex="2026-12-08"), now), [])

    def test_active_and_unknown_states_fail_closed(self):
        self.assertTrue(active_run([{"status": "queued"}]))
        self.assertTrue(active_run([{"status": "pending"}]))
        self.assertTrue(active_run([{}]))
        self.assertFalse(active_run([{"status": "completed"}]))
        self.assertFalse(active_run([]))

    def test_trial_duration(self):
        parse = datetime.fromisoformat
        self.assertFalse(within_trial(parse("2026-12-09T18:00:00+00:00")))
        self.assertTrue(within_trial(parse("2026-12-09T18:19:00+00:00")))
        self.assertTrue(within_trial(parse("2026-12-16T18:18:59+00:00")))
        self.assertFalse(within_trial(parse("2026-12-16T18:19:00+00:00")))
