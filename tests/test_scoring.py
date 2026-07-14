"""Tests for the lead scorer. Run with: python -m pytest  (or python tests/test_scoring.py)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from score_leads import (  # noqa: E402
    _size_fraction,
    _keyword_fraction,
    _membership_fraction,
    score_lead,
    score_leads,
)

ICP = {
    "criteria": {
        "title": {"weight": 30, "keywords": ["head of growth", "vp marketing"]},
        "industry": {"weight": 20, "keywords": ["saas"]},
        "company_size": {"weight": 20, "min": 20, "max": 200},
        "geography": {"weight": 15, "include": ["united states", "canada"]},
        "warm_source": {"weight": 15, "sources": ["webinar", "referral"]},
    },
    "thresholds": {"hot": 70, "warm": 45},
}


def test_keyword_fraction_matches_substring_case_insensitive():
    assert _keyword_fraction("VP Marketing, EMEA", ["vp marketing"]) == 1.0
    assert _keyword_fraction("Sales Rep", ["vp marketing"]) == 0.0
    assert _keyword_fraction("", ["vp marketing"]) == 0.0


def test_size_fraction_in_and_out_of_band():
    assert _size_fraction("100", 20, 200) == 1.0
    assert _size_fraction("20", 20, 200) == 1.0
    assert _size_fraction("200", 20, 200) == 1.0
    # Half a band width past the top -> ~0.5
    assert _size_fraction("290", 20, 200) == 0.5
    # Way outside -> 0
    assert _size_fraction("5000", 20, 200) == 0.0
    assert _size_fraction("not a number", 20, 200) == 0.0
    assert _size_fraction("1,500", 20, 200) == 0.0


def test_membership_fraction():
    assert _membership_fraction("Canada", ["united states", "canada"]) == 1.0
    assert _membership_fraction("United States of America", ["united states"]) == 1.0
    assert _membership_fraction("France", ["united states", "canada"]) == 0.0


def test_perfect_lead_is_hot():
    lead = {
        "name": "Perfect Fit",
        "title": "Head of Growth",
        "industry": "B2B SaaS",
        "company_size": "80",
        "geography": "United States",
        "source": "Webinar",
    }
    result = score_lead(lead, ICP)
    assert result.score == 100.0
    assert result.tier == "HOT"
    assert set(result.matched) == {"title", "industry", "company_size", "geography", "warm_source"}


def test_poor_lead_is_cold():
    lead = {
        "name": "Wrong Fit",
        "title": "Office Manager",
        "industry": "Construction",
        "company_size": "5",
        "geography": "India",
        "source": "Cold list",
    }
    result = score_lead(lead, ICP)
    assert result.tier == "COLD"
    assert result.score < 45


def test_results_are_sorted_by_score_desc():
    leads = [
        {"title": "Office Manager", "industry": "Construction", "company_size": "5",
         "geography": "India", "source": "Cold list"},
        {"title": "Head of Growth", "industry": "SaaS", "company_size": "80",
         "geography": "Canada", "source": "Referral"},
    ]
    scored = score_leads(leads, ICP)
    assert scored[0].score >= scored[1].score
    assert scored[0].lead["title"] == "Head of Growth"


def test_partial_credit_on_title_only():
    lead = {
        "title": "VP Marketing",
        "industry": "Retail",
        "company_size": "9000",
        "geography": "Brazil",
        "source": "Cold list",
    }
    result = score_lead(lead, ICP)
    # Only the 30-weight title criterion hits -> 30/100.
    assert result.score == 30.0
    assert "title" in result.matched


if __name__ == "__main__":
    import traceback

    funcs = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failures = 0
    for fn in funcs:
        try:
            fn()
            print(f"PASS  {fn.__name__}")
        except AssertionError:
            failures += 1
            print(f"FAIL  {fn.__name__}")
            traceback.print_exc()
    print(f"\n{len(funcs) - failures}/{len(funcs)} passed")
    sys.exit(1 if failures else 0)
