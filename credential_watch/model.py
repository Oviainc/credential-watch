"""Watchlist, breach-corpus and reset records: CSV rows in,
typed objects out. Pure stdlib.

Watchlist CSV columns (header row required):

    address, firm, person_name, role, status, enrolled_date

    address        the email address under watch, as written
    firm           the firm the address belongs to (rows are
                   grouped by it; one file may carry several
                   firms buying direct)
    person_name    the person holding the address, as written
    role           the person's role, as written
    status         "active" or "former" (see the status rule
                   below)
    enrolled_date  YYYY-MM-DD the address entered the watch;
                   may be blank

Corpus CSV columns (header row required), one file per
breach-source export; several files may be given in one run:

    address, source, first_seen_date, credential_type

    address          the address the source lists, as written
    source           the breach source's own name, as written
    first_seen_date  YYYY-MM-DD the source first listed the
                     address; may be blank in a poor export
    credential_type  password / password_hash / token / other:
                     the KIND of credential the source exposed,
                     never a value

SECURITY DISCIPLINE, enforced in the corpus loader: the
corpus format carries no password values and no hashes of
real passwords, only the credential type. A corpus file
carrying a column whose name looks like a credential value
(password, passwd, plaintext, cleartext, secret, hash and
their kin) is refused whole, with the column and the reason
named in the error. The tool never stores, prints or
transmits any credential value: none ever enters it.

Resets CSV columns (header row required):

    address, reset_confirmed_date, second_factor_confirmed_date

Both dates are YYYY-MM-DD and either may be blank: a blank
date means that confirmation has not landed. Several rows
for one address merge, keeping the earliest date of each
kind: the first confirmation is the one that counts.

Status rule (deterministic, documented, never guessed):
"active" and "former" are the documented statuses. A status
outside that list is never guessed at: the address stays on
the watchlist, is still matched (a leak does not wait for a
tidy status), is counted neither as active nor as former,
and the register names it as unrecognised.

Matching key: addresses match on the normalised form,
trimmed of surrounding whitespace and lower-cased. The
address as written is kept on the record for display.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

WATCHLIST_COLUMNS = [
    "address", "firm", "person_name", "role", "status",
    "enrolled_date",
]

CORPUS_COLUMNS = [
    "address", "source", "first_seen_date", "credential_type",
]

RESET_COLUMNS = [
    "address", "reset_confirmed_date",
    "second_factor_confirmed_date",
]

ACTIVE_STATUS = "active"
FORMER_STATUS = "former"

# Column-name fragments that mark a credential VALUE column.
# The corpus format carries credential types only; a column
# whose squashed name contains any of these is refused whole.
FORBIDDEN_MARKERS = (
    "password", "passwd", "plaintext", "cleartext", "secret",
    "hash", "pwd", "sha1", "sha256", "md5", "ntlm",
)


def _clean(value) -> str:
    return ("" if value is None else str(value)).strip()


def normalize_address(value) -> str:
    """The matching key for an address: trimmed, lower-cased."""
    return _clean(value).lower()


def _date_or_none(value) -> date | None:
    raw = _clean(value)
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


@dataclass
class WatchEntry:
    address: str  # as written in the source, cleaned
    firm: str
    person_name: str
    role: str
    status: str  # normalised lower-case
    enrolled_date: date | None
    source_row: int  # 1-based data row in the source file

    @property
    def key(self) -> str:
        return normalize_address(self.address)

    @property
    def is_active(self) -> bool:
        return self.status == ACTIVE_STATUS

    @property
    def is_former(self) -> bool:
        return self.status == FORMER_STATUS

    @property
    def status_recognised(self) -> bool:
        return self.is_active or self.is_former


@dataclass
class CorpusEntry:
    address: str  # as written in the source, cleaned
    source: str  # the breach source's name, as written
    first_seen_date: date | None
    credential_types: list[str] = field(default_factory=list)
    source_row: int = 0  # 1-based data row in its source file
    source_file: str = ""  # file name the entry was read from

    @property
    def key(self) -> str:
        return normalize_address(self.address)


@dataclass
class Reset:
    address: str  # as written in the source, cleaned
    reset_confirmed_date: date | None = None
    second_factor_confirmed_date: date | None = None

    @property
    def key(self) -> str:
        return normalize_address(self.address)


def _check_columns(path: Path, reader, required: list[str],
                   label: str) -> None:
    missing = [c for c in required
               if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(
            f"{path.name}: {label} file is missing required "
            f"column(s): {', '.join(missing)}")


def _check_corpus_columns(path: Path, reader) -> None:
    """Refuse a corpus file carrying a credential value column.

    The corpus format carries credential types only, never
    values. A column whose squashed name contains a forbidden
    marker is a value column by the look of it, and the whole
    file is refused with the column and the reason named.
    """
    for name in reader.fieldnames or []:
        squashed = re.sub(r"[^a-z0-9]", "", name.lower())
        for marker in FORBIDDEN_MARKERS:
            if marker in squashed:
                raise ValueError(
                    f"{path.name}: corpus refused: column "
                    f"'{name}' looks like a credential value "
                    f"column (matches '{marker}'). The corpus "
                    f"format carries credential types only, "
                    f"never password values or hashes of real "
                    f"passwords. Remove the column and export "
                    f"again.")


def watch_from_row(row: dict, source_row: int) -> WatchEntry:
    return WatchEntry(
        address=_clean(row.get("address")),
        firm=_clean(row.get("firm")),
        person_name=_clean(row.get("person_name")),
        role=_clean(row.get("role")),
        status=_clean(row.get("status")).lower(),
        enrolled_date=_date_or_none(row.get("enrolled_date")),
        source_row=source_row,
    )


def load_watchlist(path: Path) -> list[WatchEntry]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        _check_columns(path, reader, WATCHLIST_COLUMNS,
                       "watchlist")
        return [watch_from_row(row, i + 1)
                for i, row in enumerate(reader) if any(row.values())]


def corpus_from_row(row: dict, source_row: int,
                    source_file: str) -> CorpusEntry:
    credential_type = _clean(row.get("credential_type")).lower()
    return CorpusEntry(
        address=_clean(row.get("address")),
        source=_clean(row.get("source")),
        first_seen_date=_date_or_none(row.get("first_seen_date")),
        credential_types=[credential_type] if credential_type
        else [],
        source_row=source_row,
        source_file=source_file,
    )


def load_corpus(path: Path) -> list[CorpusEntry]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        _check_corpus_columns(path, reader)
        _check_columns(path, reader, CORPUS_COLUMNS, "corpus")
        return [corpus_from_row(row, i + 1, path.name)
                for i, row in enumerate(reader) if any(row.values())]


def load_resets(path: Path) -> dict[str, Reset]:
    """Read the resets file, keyed by normalised address.

    Several rows for one address merge, keeping the earliest
    date of each kind: the first confirmation is the one that
    counts.
    """
    resets: dict[str, Reset] = {}
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        _check_columns(path, reader, RESET_COLUMNS, "resets")
        for row in reader:
            if not any(row.values()):
                continue
            address = _clean(row.get("address"))
            if not address:
                continue
            key = normalize_address(address)
            reset_date = _date_or_none(
                row.get("reset_confirmed_date"))
            factor_date = _date_or_none(
                row.get("second_factor_confirmed_date"))
            existing = resets.get(key)
            if existing is None:
                resets[key] = Reset(
                    address=address,
                    reset_confirmed_date=reset_date,
                    second_factor_confirmed_date=factor_date)
                continue
            if reset_date is not None and (
                    existing.reset_confirmed_date is None
                    or reset_date < existing.reset_confirmed_date):
                existing.reset_confirmed_date = reset_date
            if factor_date is not None and (
                    existing.second_factor_confirmed_date is None
                    or factor_date
                    < existing.second_factor_confirmed_date):
                existing.second_factor_confirmed_date = factor_date
    return resets
