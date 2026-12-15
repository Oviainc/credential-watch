"""CLI: a watchlist CSV, one or more corpus CSVs and an
optional resets CSV in, one register and one chase list per
firm out.

    python -m credential_watch watchlist.csv --corpus corpus-a.csv corpus-b.csv --resets resets.csv --out ./out
    python -m credential_watch watchlist.csv --corpus corpus-a.csv --out ./out --today 2026-12-14

--corpus accepts several files in one run, one per breach
source export. --resets may be omitted, in which case no
exposure is closed and every reset reads unconfirmed.
--today fixes the date the days-open counts and chase stages
are measured against (default: the real current date). Local
only: nothing is sent anywhere, and no credential value is
read, stored or printed at any point.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .analyze import analyze_firm, dedupe_corpus, match_exposures
from .model import load_corpus, load_resets, load_watchlist
from .report import write_outputs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="credential_watch")
    ap.add_argument("watchlist_csv",
                    help="CSV of addresses under watch "
                         "(see README for format)")
    ap.add_argument("--corpus", nargs="+", required=True,
                    help="one or more breach-corpus CSV "
                         "exports, credential types only")
    ap.add_argument("--resets", default=None,
                    help="resets CSV (default: no resets on "
                         "file, nothing closes)")
    ap.add_argument("--out", default="credential-watch-out",
                    help="output directory for registers and "
                         "chase lists")
    ap.add_argument("--today", default=None,
                    help="measurement date YYYY-MM-DD "
                         "(default: today)")
    args = ap.parse_args(argv)

    if args.today:
        try:
            today = date.fromisoformat(args.today)
        except ValueError:
            print(f"invalid --today date: {args.today}",
                  file=sys.stderr)
            return 2
    else:
        today = date.today()

    try:
        watchlist = load_watchlist(Path(args.watchlist_csv))
    except (OSError, ValueError) as exc:
        print(f"cannot read watchlist: {exc}", file=sys.stderr)
        return 2
    if not watchlist:
        print("no addresses in watchlist", file=sys.stderr)
        return 2

    corpus: list = []
    rows_read = 0
    for corpus_path in args.corpus:
        try:
            entries = load_corpus(Path(corpus_path))
        except (OSError, ValueError) as exc:
            print(f"cannot read corpus: {exc}", file=sys.stderr)
            return 2
        rows_read += len(entries)
        corpus.extend(entries)
    corpus = dedupe_corpus(corpus)

    resets = {}
    if args.resets:
        try:
            resets = load_resets(Path(args.resets))
        except (OSError, ValueError) as exc:
            print(f"cannot read resets: {exc}", file=sys.stderr)
            return 2

    exposures, unmatched = match_exposures(
        watchlist, corpus, resets, today)
    matched_entries = sum(len(e.entries) for e in exposures)
    print(f"corpus: {rows_read} row(s) read, {len(corpus)} "
          f"after duplicate merging, {matched_entries} matched "
          f"to the watchlist, {len(unmatched)} not on any "
          f"watchlist")

    out_dir = Path(args.out)
    firms = sorted({w.firm for w in watchlist})
    for firm in firms:
        report = analyze_firm(firm, watchlist, exposures, today)
        write_outputs(report, out_dir, today)
        print(f"{firm}: {len(report.watchlist)} address(es) "
              f"under watch, {len(report.exposures)} "
              f"exposure(s) opened "
              f"({len(report.open_exposures())} open, "
              f"{len(report.closed_exposures())} closed), "
              f"{report.resets_confirmed()} reset(s) "
              f"confirmed, "
              f"{len(report.multi_source_exposures())} "
              f"escalated, "
              f"{len(report.former_staff_exposures())} "
              f"former-staff exposure(s) -> {out_dir}")
    return 0
