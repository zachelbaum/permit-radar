"""Party-name matching with false-positive discipline.

The naive approach — case-insensitive substring search — is how permit-watch
tools end up alerting a client that "Summit Construction" pulled a permit when
the record actually says "Summit Ridge Homeowners Association". On real permit
data, naive substring matching can be wrong most of the time.

This module never returns a bare boolean. Every hit carries a tier:

  EXACT   — normalized names are identical. Safe to alert on.
  STRONG  — every token of the watched name appears in the record name,
            in order, and the record name adds at most one extra token.
            Safe to alert on, shown with the raw record string.
  WEAK    — token overlap exists but the names are not equivalent.
            Never alerted; listed separately for human review.

An alert a client can't trust is worse than no alert at all — WEAK hits going
to a review queue instead of the report is the entire point of this module.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Legal suffixes and noise tokens that carry no identity signal.
_NOISE = {
    "llc", "inc", "incorporated", "corp", "corporation", "co", "company",
    "ltd", "llp", "lp", "pllc", "pc", "the", "of", "and", "&",
}

_TIER_RANK = {"EXACT": 0, "STRONG": 1, "WEAK": 2}


def normalize(name: str) -> list[str]:
    """Lowercase, strip punctuation, drop legal-suffix noise tokens."""
    tokens = re.split(r"[^a-z0-9]+", name.lower())
    return [t for t in tokens if t and t not in _NOISE]


@dataclass
class Match:
    watched: str        # the name from the watchlist, as configured
    recorded: str       # the raw party string on the permit record
    tier: str           # EXACT | STRONG | WEAK

    @property
    def alertable(self) -> bool:
        return self.tier in ("EXACT", "STRONG")


def classify(watched: str, recorded: str) -> Match | None:
    """Classify one watchlist name against one record party string."""
    w, r = normalize(watched), normalize(recorded)
    if not w or not r:
        return None
    if w == r:
        return Match(watched, recorded, "EXACT")

    # STRONG: watched tokens appear as an in-order subsequence of the record,
    # and the record adds at most one token beyond the watched name.
    it = iter(r)
    in_order = all(any(tok == cand for cand in it) for tok in w)
    if in_order and set(w) <= set(r) and len(r) - len(w) <= 1:
        return Match(watched, recorded, "STRONG")

    # WEAK: meaningful token overlap, but not equivalence. Review queue only.
    # For multi-token names, one shared token (often a generic trade word like
    # "builders") is noise, not signal — require at least two shared tokens so
    # the review queue stays reviewable.
    overlap = set(w) & set(r)
    required = 1 if len(w) == 1 else 2
    if len(overlap) >= required:
        return Match(watched, recorded, "WEAK")
    return None


def best_match(watchlist: list[str], recorded: str) -> Match | None:
    """Best classification of a record party string against a whole watchlist."""
    hits = [m for m in (classify(w, recorded) for w in watchlist) if m]
    if not hits:
        return None
    return sorted(hits, key=lambda m: _TIER_RANK[m.tier])[0]
