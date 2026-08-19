# permit-radar

Watch any Socrata-backed city permit feed for activity that matters to you — competitor filings, client names, market volume in your trades — and get a clean weekly digest.

**Zero dependencies.** Python 3.10+ standard library only. If you have Python, it runs.

```bash
python -m permit_radar --config config.example.json
```

The example config points at Seattle's live building-permits dataset and produces a report like [samples/seattle-residential-30d.md](samples/seattle-residential-30d.md) — generated against real data, not mocked.

## What it does

1. **🔔 Watchlist hits** — permits naming companies you care about. Only high-confidence matches alert.
2. **👀 Review queue** — near-miss name matches a human should eyeball. Never auto-alerted.
3. **📈 Market pulse** — recent filing volume in your configured permit classes.

## Why the matching tiers are the whole point

Most permit-watch scripts do case-insensitive substring search, which happily reports that *Summit Construction* pulled a permit when the record says *Summit Ridge Homeowners Association*. On real municipal data, naive matching produces alerts that are wrong often enough that people stop reading them — and an alert nobody trusts is worse than no alert.

`permit_radar/matching.py` never returns a bare yes/no. Every hit is tiered:

| Tier | Meaning | Behavior |
|---|---|---|
| `EXACT` | normalized names identical (legal suffixes like LLC/Inc stripped) | alerts |
| `STRONG` | watched name appears in order, at most one extra token | alerts, shows raw record string |
| `WEAK` | token overlap without equivalence | review queue only, never alerts |

## Pointing it at your city

Any of the hundreds of Socrata open-data portals works. Edit `config.json`:

```jsonc
{
  "domain": "data.seattle.gov",        // your city's portal
  "dataset_id": "76t5-zqzr",           // the permits dataset id
  "date_field": "applieddate",         // or issueddate
  "party_field": "contractorcompanyname",
  "lookback_days": 30,
  "extra_where": "permitclassmapped = 'Residential'",  // any SoQL filter
  "watchlist": ["Your Competitor LLC", "A Client You Track"]
}
```

Responses are cached locally for 6 hours (`.cache/`), requests are paced, and pagination stops loudly at a 50k-row ceiling rather than looping forever on a bad filter. Set `SOCRATA_APP_TOKEN` if you have one; it's optional.

## Built by

[Elbaum Solutions](https://elbaumsolutions.com) — custom AI back-office systems for construction, real estate, and field-service businesses. This is a small, self-contained cut of the data-harvesting layer used in production client systems.
