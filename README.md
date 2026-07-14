# hot-leads

A tiny, dependency-free lead-scoring tool. Feed it a CSV of leads and your
Ideal Customer Profile (ICP), and it ranks the hottest leads to the top with a
reason for every score.

No installs, no accounts — just Python 3.9+.

## Quick start

```bash
# Score the bundled example leads against the example ICP
python score_leads.py leads.example.csv

# Score your own list, keep only WARM+ leads in the output
python score_leads.py leads.csv --min-tier WARM --out hot.csv
```

You get a console summary (tier counts + the top N leads) and a
`scored_leads.csv` with three added columns: `score` (0–100), `tier`
(HOT / WARM / COLD), and `reasons` (which criteria matched or missed).

## Your worksheet → `icp.json`

The scorer is driven entirely by `icp.json`. Every field on the "ideal buyer"
worksheet maps to a criterion with a **weight** (how much it counts) and the
values to match against:

| Worksheet field                              | ICP criterion   | How it matches |
|----------------------------------------------|-----------------|----------------|
| Ideal buyer (one sentence)                   | `ideal_buyer`   | Notes only — not scored |
| Target titles                                | `title`         | Keyword appears in the lead's title |
| Industry / niche                             | `industry`      | Keyword appears in the lead's industry |
| Company size (e.g. 20 to 200)                | `company_size`  | Inside `min`–`max` = full credit; partial credit just outside |
| Geography                                    | `geography`     | Lead's location is in your `include` list |
| Where your warmest leads are (opt-ins, etc.) | `warm_source`   | Lead's `source` is in your `sources` list |

The `weight` values are relative — they don't have to sum to 100. A lead that
matches every criterion scores 100; the final score is the weighted percentage
of criteria it hits.

Set the HOT / WARM cutoffs under `thresholds`:

```json
"thresholds": { "hot": 70, "warm": 45 }
```

Edit `icp.json` to describe *your* buyer, then re-run. Nothing else to change.

## Your leads CSV

A header row plus one lead per line. Recognized columns:

```
name,title,company,industry,company_size,geography,source,email
```

`title`, `industry`, `company_size`, `geography`, and `source` feed the score.
`name`, `company`, and `email` are carried through untouched. Missing columns
just score 0 for that criterion — the tool won't crash on a sparse list.

> Your real `leads.csv` is git-ignored so you don't accidentally commit lead
> lists. The `.example` files are safe sample data.

## Options

```
python score_leads.py LEADS.csv [options]

  --icp PATH        ICP config to score against   (default: icp.json)
  --out PATH        Where to write the scored CSV (default: scored_leads.csv)
  --top N           How many leads to show in the summary (default: 10)
  --min-tier TIER   Only write HOT / WARM / COLD-or-hotter to the output
```

## Tests

```bash
python tests/test_scoring.py     # or: python -m pytest
```
