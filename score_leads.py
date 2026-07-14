#!/usr/bin/env python3
"""Score a list of leads against your Ideal Customer Profile (ICP).

The ICP mirrors the "ideal buyer" worksheet: target titles, industry/niche,
company size, geography, and where your warmest leads come from. Each lead is
scored 0-100 against those criteria, given a tier (HOT / WARM / COLD), and
ranked so the hottest leads float to the top.

Usage:
    python score_leads.py leads.csv
    python score_leads.py leads.csv --icp icp.json --out scored.csv --top 20

No third-party dependencies -- standard library only.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass, field
from typing import Any


# --------------------------------------------------------------------------- #
# ICP config
# --------------------------------------------------------------------------- #

DEFAULT_ICP_PATH = "icp.json"


def load_icp(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        icp = json.load(fh)
    _validate_icp(icp)
    return icp


def _validate_icp(icp: dict[str, Any]) -> None:
    if "criteria" not in icp:
        raise ValueError("ICP is missing a 'criteria' section.")
    total = sum(c.get("weight", 0) for c in icp["criteria"].values())
    if total <= 0:
        raise ValueError("ICP criteria weights must sum to a positive number.")
    thresholds = icp.get("thresholds", {})
    hot = thresholds.get("hot", 70)
    warm = thresholds.get("warm", 45)
    if not (0 <= warm <= hot <= 100):
        raise ValueError(
            f"Thresholds must satisfy 0 <= warm ({warm}) <= hot ({hot}) <= 100."
        )


# --------------------------------------------------------------------------- #
# Matching helpers -- each returns a fraction in [0.0, 1.0]
# --------------------------------------------------------------------------- #

def _norm(value: str) -> str:
    return (value or "").strip().lower()


def _keyword_fraction(value: str, keywords: list[str]) -> float:
    """1.0 if any configured keyword appears in the value, else 0.0."""
    text = _norm(value)
    if not text:
        return 0.0
    return 1.0 if any(_norm(k) in text for k in keywords) else 0.0


def _size_fraction(value: str, lo: int, hi: int) -> float:
    """Full credit inside [lo, hi]; linear taper out to 2x the band width."""
    try:
        size = int(float(str(value).replace(",", "").strip()))
    except (TypeError, ValueError):
        return 0.0
    if lo <= size <= hi:
        return 1.0
    band = max(hi - lo, 1)
    if size < lo:
        distance = lo - size
    else:
        distance = size - hi
    return max(0.0, 1.0 - distance / band)


def _membership_fraction(value: str, options: list[str]) -> float:
    text = _norm(value)
    if not text:
        return 0.0
    return 1.0 if any(_norm(o) == text or _norm(o) in text for o in options) else 0.0


# --------------------------------------------------------------------------- #
# Scoring
# --------------------------------------------------------------------------- #

@dataclass
class ScoredLead:
    lead: dict[str, str]
    score: float
    tier: str
    matched: list[str] = field(default_factory=list)
    missed: list[str] = field(default_factory=list)

    @property
    def reasons(self) -> str:
        parts = []
        if self.matched:
            parts.append("matched: " + ", ".join(self.matched))
        if self.missed:
            parts.append("missed: " + ", ".join(self.missed))
        return " | ".join(parts)


# maps an ICP criterion name to (lead column, scoring function)
def _score_criterion(name: str, cfg: dict[str, Any], lead: dict[str, str]) -> float:
    if name == "title":
        return _keyword_fraction(lead.get("title", ""), cfg.get("keywords", []))
    if name == "industry":
        return _keyword_fraction(lead.get("industry", ""), cfg.get("keywords", []))
    if name == "company_size":
        return _size_fraction(
            lead.get("company_size", ""), cfg.get("min", 0), cfg.get("max", 10 ** 9)
        )
    if name == "geography":
        return _membership_fraction(lead.get("geography", ""), cfg.get("include", []))
    if name == "warm_source":
        return _membership_fraction(lead.get("source", ""), cfg.get("sources", []))
    # Unknown criterion -- ignore rather than crash so the ICP stays flexible.
    return 0.0


def score_lead(lead: dict[str, str], icp: dict[str, Any]) -> ScoredLead:
    criteria = icp["criteria"]
    total_weight = sum(c.get("weight", 0) for c in criteria.values())
    earned = 0.0
    matched: list[str] = []
    missed: list[str] = []

    for name, cfg in criteria.items():
        weight = cfg.get("weight", 0)
        if weight <= 0:
            continue
        fraction = _score_criterion(name, cfg, lead)
        earned += fraction * weight
        if fraction >= 0.999:
            matched.append(name)
        elif fraction > 0:
            matched.append(f"{name} (partial)")
        else:
            missed.append(name)

    score = round(100 * earned / total_weight, 1)
    thresholds = icp.get("thresholds", {})
    hot = thresholds.get("hot", 70)
    warm = thresholds.get("warm", 45)
    if score >= hot:
        tier = "HOT"
    elif score >= warm:
        tier = "WARM"
    else:
        tier = "COLD"

    return ScoredLead(lead=lead, score=score, tier=tier, matched=matched, missed=missed)


def score_leads(leads: list[dict[str, str]], icp: dict[str, Any]) -> list[ScoredLead]:
    scored = [score_lead(lead, icp) for lead in leads]
    scored.sort(key=lambda s: s.score, reverse=True)
    return scored


# --------------------------------------------------------------------------- #
# I/O
# --------------------------------------------------------------------------- #

def read_leads(path: str) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError(f"{path} appears to be empty.")
        return [dict(row) for row in reader]


def write_scored(path: str, scored: list[ScoredLead]) -> None:
    if not scored:
        return
    base_cols = list(scored[0].lead.keys())
    extra = ["score", "tier", "reasons"]
    fieldnames = base_cols + [c for c in extra if c not in base_cols]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for s in scored:
            row = dict(s.lead)
            row["score"] = s.score
            row["tier"] = s.tier
            row["reasons"] = s.reasons
            writer.writerow(row)


def print_summary(scored: list[ScoredLead], top: int) -> None:
    tiers = {"HOT": 0, "WARM": 0, "COLD": 0}
    for s in scored:
        tiers[s.tier] += 1

    print(f"\nScored {len(scored)} leads")
    print(f"  HOT  {tiers['HOT']:>4}   (>= hot threshold)")
    print(f"  WARM {tiers['WARM']:>4}")
    print(f"  COLD {tiers['COLD']:>4}\n")

    shown = scored[:top]
    name_w = max([len("Lead")] + [len(_lead_name(s.lead)) for s in shown])
    title_w = max([len("Title")] + [len(s.lead.get("title", "")) for s in shown])
    print(f"Top {len(shown)} leads:")
    print(f"  {'Score':>5}  {'Tier':<4}  {'Lead':<{name_w}}  {'Title':<{title_w}}")
    print(f"  {'-' * 5}  {'-' * 4}  {'-' * name_w}  {'-' * title_w}")
    for s in shown:
        print(
            f"  {s.score:>5}  {s.tier:<4}  "
            f"{_lead_name(s.lead):<{name_w}}  {s.lead.get('title', ''):<{title_w}}"
        )
    print()


def _lead_name(lead: dict[str, str]) -> str:
    return lead.get("name") or lead.get("company") or lead.get("email") or "(unknown)"


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Score and rank leads against your Ideal Customer Profile."
    )
    parser.add_argument("leads", help="Path to a CSV of leads.")
    parser.add_argument(
        "--icp", default=DEFAULT_ICP_PATH, help="Path to the ICP JSON (default: icp.json)."
    )
    parser.add_argument(
        "--out", default="scored_leads.csv", help="Where to write the scored CSV."
    )
    parser.add_argument(
        "--top", type=int, default=10, help="How many leads to show in the summary."
    )
    parser.add_argument(
        "--min-tier",
        choices=["HOT", "WARM", "COLD"],
        default="COLD",
        help="Only write leads at this tier or hotter to the output CSV.",
    )
    args = parser.parse_args(argv)

    try:
        icp = load_icp(args.icp)
        leads = read_leads(args.leads)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if not leads:
        print("error: no leads found in input file.", file=sys.stderr)
        return 1

    scored = score_leads(leads, icp)

    rank = {"HOT": 3, "WARM": 2, "COLD": 1}
    cutoff = rank[args.min_tier]
    to_write = [s for s in scored if rank[s.tier] >= cutoff]
    write_scored(args.out, to_write)

    print_summary(scored, args.top)
    print(f"Wrote {len(to_write)} leads to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
