"""Watch engine: watchlist, corpus entries and resets in,
exposures, escalations and chase stages out.

Matching: a corpus entry matches a watchlist address when the
normalised addresses are equal (trimmed, lower-cased; see
model.py). Corpus entries that match no watchlist address are
returned as unmatched: they belong to no firm on the watch
and open nothing.

Duplicate-source merging: the same address in the same
source with the same first-seen date counts once, however
many rows the export repeats it on. Merged rows union their
credential types onto the surviving entry, so no type the
source named is lost. The same address in the same source on
a different date, or in a different source, is a separate
entry.

Exposure records: one per matched address, however many
entries name it. The record carries the sources (one entry
per source name), the earliest first-seen date across its
entries, and the union of credential types. An address
exposed in more than one source is escalated: repeat
exposure is the priority signal, because the credential has
circulated further and a reset on one service leaves the
copies in the other sources live.

Closure: an exposure closes when the resets file confirms
BOTH a password reset and a fresh second factor for the
address. The close date is the later of the two
confirmations, the day the exposure actually ended. A reset
without the second factor (or the reverse) is recorded and
counted, and the exposure stays open and keeps being chased:
half a closure is not a closure.

Days open: for an open exposure, today minus the earliest
first-seen date; for a closed one, close date minus first
seen. An entry whose export carries no readable date still
opens an exposure; its first seen is reported as unknown,
its days open stay unknown, and its chase stage is the alert
stage, because the exposure has just been found.

Reset chase stages, counted from the first-seen date:

    stage 1  alert       day 0 to 2 days open
    stage 2  chase       3 to 6 days open
    stage 3  escalation  7 to 13 days open
    stage 4  critical    14 days open and over

One exposure per address, so an address is never chased
twice for the same leak set.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .model import CorpusEntry, Reset, WatchEntry


def chase_stage(days_open: int) -> tuple[int, str]:
    """Chase stage for an open exposure, counted from its
    first-seen date under the table in the module docstring."""
    if days_open < 3:
        return 1, "alert"
    if days_open < 7:
        return 2, "chase"
    if days_open < 14:
        return 3, "escalation"
    return 4, "critical"


def dedupe_corpus(entries: list[CorpusEntry]) -> list[CorpusEntry]:
    """Merge duplicate entries: same normalised address, same
    source, same first-seen date counts once. Credential types
    from merged rows union onto the surviving entry."""
    merged: dict[tuple, CorpusEntry] = {}
    order: list[CorpusEntry] = []
    for entry in entries:
        key = (entry.key, entry.source.lower(),
               entry.first_seen_date)
        kept = merged.get(key)
        if kept is None:
            kept = CorpusEntry(
                address=entry.address, source=entry.source,
                first_seen_date=entry.first_seen_date,
                credential_types=list(entry.credential_types),
                source_row=entry.source_row,
                source_file=entry.source_file)
            merged[key] = kept
            order.append(kept)
            continue
        for credential_type in entry.credential_types:
            if credential_type not in kept.credential_types:
                kept.credential_types.append(credential_type)
    for entry in order:
        entry.credential_types.sort()
    return order


@dataclass
class Exposure:
    watch: WatchEntry
    entries: list[CorpusEntry]  # deduped entries naming it
    sources: list[str]  # one per source name, sorted
    credential_types: list[str]  # union across entries, sorted
    first_seen: date | None  # earliest across entries
    reset: Reset | None
    today: date

    @property
    def multi_source(self) -> bool:
        """Escalation flag: exposed in more than one source."""
        return len(self.sources) > 1

    @property
    def reset_confirmed(self) -> bool:
        return (self.reset is not None
                and self.reset.reset_confirmed_date is not None)

    @property
    def closed(self) -> bool:
        return (self.reset is not None
                and self.reset.reset_confirmed_date is not None
                and self.reset.second_factor_confirmed_date
                is not None)

    @property
    def close_date(self) -> date | None:
        if not self.closed:
            return None
        return max(self.reset.reset_confirmed_date,
                   self.reset.second_factor_confirmed_date)

    def days_open(self) -> int | None:
        """Days the exposure has been (or was) open, or None
        when no first-seen date is on record."""
        if self.first_seen is None:
            return None
        end = self.close_date if self.closed else self.today
        return (end - self.first_seen).days

    def stage(self) -> tuple[int, str] | None:
        """Chase stage for an open exposure; None once closed.
        An exposure with no first-seen date on record sits at
        the alert stage: it has just been found."""
        if self.closed:
            return None
        days = self.days_open()
        if days is None:
            return 1, "alert"
        return chase_stage(days)


@dataclass
class FirmReport:
    firm: str
    watchlist: list[WatchEntry]
    exposures: list[Exposure]
    today: date

    def open_exposures(self) -> list[Exposure]:
        return [e for e in self.exposures if not e.closed]

    def closed_exposures(self) -> list[Exposure]:
        return [e for e in self.exposures if e.closed]

    def resets_confirmed(self) -> int:
        return sum(1 for e in self.exposures if e.reset_confirmed)

    def multi_source_exposures(self) -> list[Exposure]:
        return [e for e in self.exposures if e.multi_source]

    def former_staff_exposures(self) -> list[Exposure]:
        """Exposures on former-staff addresses, listed for
        closure: the account itself should not still exist."""
        return [e for e in self.exposures if e.watch.is_former]

    def unrecognised_entries(self) -> list[WatchEntry]:
        return [w for w in self.watchlist
                if not w.status_recognised]

    def active_count(self) -> int:
        return sum(1 for w in self.watchlist if w.is_active)

    def former_count(self) -> int:
        return sum(1 for w in self.watchlist if w.is_former)


def match_exposures(
        watchlist: list[WatchEntry],
        corpus_entries: list[CorpusEntry],
        resets: dict[str, Reset],
        today: date) -> tuple[list[Exposure], list[CorpusEntry]]:
    """Match deduped corpus entries against the watchlist.

    Returns (exposures, unmatched entries). The watchlist is
    keyed by normalised address; when two watchlist rows carry
    the same normalised address, the first row wins and the
    address is watched once.
    """
    by_key: dict[str, WatchEntry] = {}
    for entry in watchlist:
        by_key.setdefault(entry.key, entry)

    matched: dict[str, list[CorpusEntry]] = {}
    unmatched: list[CorpusEntry] = []
    for entry in corpus_entries:
        if entry.key in by_key:
            matched.setdefault(entry.key, []).append(entry)
        else:
            unmatched.append(entry)

    exposures: list[Exposure] = []
    for key, entries in matched.items():
        watch = by_key[key]
        sources = sorted({e.source for e in entries},
                         key=str.lower)
        types = sorted({t for e in entries
                        for t in e.credential_types})
        dated = [e.first_seen_date for e in entries
                 if e.first_seen_date is not None]
        exposures.append(Exposure(
            watch=watch,
            entries=sorted(
                entries,
                key=lambda e: (e.first_seen_date is None,
                               e.first_seen_date or date.min,
                               e.source.lower())),
            sources=sources,
            credential_types=types,
            first_seen=min(dated) if dated else None,
            reset=resets.get(key),
            today=today))
    exposures.sort(key=lambda e: e.watch.key)
    return exposures, unmatched


def analyze_firm(firm: str, watchlist: list[WatchEntry],
                 exposures: list[Exposure],
                 today: date) -> FirmReport:
    return FirmReport(
        firm=firm,
        watchlist=[w for w in watchlist if w.firm == firm],
        exposures=[e for e in exposures if e.watch.firm == firm],
        today=today)
