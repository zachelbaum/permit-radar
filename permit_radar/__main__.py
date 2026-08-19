"""permit-radar — watch a city's permit feed for activity that matters to you.

Usage:
    python -m permit_radar --config config.json [--out report.md]

Produces a markdown digest:
  1. Watchlist hits (EXACT/STRONG only) — permits naming companies you watch.
  2. Review queue — WEAK name matches a human should eyeball, never auto-alerted.
  3. Market pulse — recent filings in the configured permit classes.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta

from . import soda
from .matching import best_match


def load_config(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    for key in ("domain", "dataset_id", "date_field", "party_field", "lookback_days"):
        if key not in cfg:
            sys.exit(f"config missing required key: {key}")
    return cfg


def fetch_window(cfg: dict) -> list[dict]:
    since = (date.today() - timedelta(days=int(cfg["lookback_days"]))).isoformat()
    where = f"{cfg['date_field']} >= '{since}'"
    if cfg.get("extra_where"):
        where += f" AND ({cfg['extra_where']})"
    return soda.query(
        cfg["domain"], cfg["dataset_id"],
        where=where, order=f"{cfg['date_field']} DESC",
    )


def render(cfg: dict, rows: list[dict]) -> str:
    watchlist = cfg.get("watchlist", [])
    party_field = cfg["party_field"]
    fields = cfg.get("report_fields", ["permitnum", "description", "statuscurrent"])

    alerts, review = [], []
    for row in rows:
        party = row.get(party_field)
        if not party or not watchlist:
            continue
        m = best_match(watchlist, party)
        if m is None:
            continue
        (alerts if m.alertable else review).append((m, row))

    def line(row: dict) -> str:
        cells = [str(row.get(f, "—"))[:90] for f in fields]
        url = (row.get("link") or {}).get("url", "")
        return "- " + " · ".join(cells) + (f" · [record]({url})" if url else "")

    out = [f"# Permit radar — {cfg['domain']} · last {cfg['lookback_days']} days",
           f"*{len(rows)} permits in window · generated {date.today().isoformat()}*", ""]

    out.append(f"## 🔔 Watchlist hits ({len(alerts)})")
    if alerts:
        for m, row in alerts:
            out.append(f"- **{m.watched}** ({m.tier}: record says “{m.recorded}”)")
            out.append("  " + line(row).lstrip("- "))
    else:
        out.append("*none — and that is a real answer, not a silent failure*")
    out.append("")

    out.append(f"## 👀 Review queue — weak matches, not alerted ({len(review)})")
    if review:
        out += [f"- “{m.recorded}” weakly resembles watched “{m.watched}” — verify before acting"
                for m, row in review]
    else:
        out.append("*empty*")
    out.append("")

    out.append("## 📈 Market pulse — most recent filings in window")
    out += [line(row) for row in rows[: cfg.get("pulse_rows", 15)]]
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(prog="permit-radar")
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", default=None, help="write markdown here (default: stdout)")
    args = ap.parse_args()

    cfg = load_config(args.config)
    rows = fetch_window(cfg)
    report = render(cfg, rows)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"wrote {args.out} ({len(rows)} permits in window)")
    else:
        print(report)


if __name__ == "__main__":
    main()
