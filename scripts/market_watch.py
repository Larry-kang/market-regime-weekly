"""Seven-day end-of-day freshness watchdog. No provider calls on healthy ticks."""
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

TRIAL_START = datetime(2026, 12, 9, 18, 19, tzinfo=timezone.utc)
TRIAL_END = TRIAL_START + timedelta(days=7)
# Grace after a close must cover the matching primary schedule plus queue time.
ANCHORS = {
    "btc": ("BTC-USD", 50),
    "eth": ("ETH-USD", 50),
    "taiex": ("^TWII", 50),
    "tw0050": ("0050.TW", 50),
    "sp500": ("^GSPC", 150),
    "qqq": ("QQQ", 150),
}


def within_trial(now):
    return TRIAL_START <= now < TRIAL_END


def stale_markets(snapshot, now):
    from .equity_close import expected_completed_close

    assets = snapshot["assets"]
    if not isinstance(assets, dict):
        raise ValueError("Snapshot has no readable assets object")
    result = []
    for key, (symbol, grace_minutes) in ANCHORS.items():
        due = expected_completed_close(symbol, now - timedelta(minutes=grace_minutes))
        actual = assets.get(key, {}).get("latest_date")
        actual_date = datetime.fromisoformat(actual).date() if actual else None
        if actual_date is None or actual_date < due:
            result.append((key, due.isoformat(), actual))
    return result


def active_run(runs):
    return any(run.get("status") != "completed" for run in runs)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--snapshot", type=Path, default=Path("docs/data/latest.json"))
    cli.add_argument("--runs", type=Path)
    cli.add_argument("--trial-active", action="store_true")
    cli.add_argument("--github-output", type=Path)
    args = cli.parse_args()
    now = datetime.now(timezone.utc)
    if args.trial_active:
        print("true" if within_trial(now) else "false")
        return
    if args.runs is None or args.github_output is None:
        cli.error("--runs and --github-output are required unless using --trial-active")
    dispatch = False
    if not within_trial(now):
        print(f"[watch] outside trial {TRIAL_START.isoformat()} through {TRIAL_END.isoformat()}")
    else:
        stale = stale_markets(json.loads(args.snapshot.read_text(encoding="utf-8")), now)
        response = json.loads(args.runs.read_text(encoding="utf-8"))
        runs = response["workflow_runs"]
        if not isinstance(runs, list):
            raise ValueError("Invalid workflow runs response")
        for key, expected, actual in stale:
            print(f"[watch] {key}: date={actual}, expected={expected}")
        running = active_run(runs)
        dispatch = bool(stale) and not running
        state = "dispatch" if dispatch else ("collector active" if running and stale else "fresh")
        print(f"[watch] {state}: stale_assets={len(stale)}")
    with args.github_output.open("a", encoding="utf-8") as output:
        output.write(f"dispatch={'true' if dispatch else 'false'}\n")


if __name__ == "__main__":
    main()
