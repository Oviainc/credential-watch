# Credential Watch: Identifiants Fuités Veillés

![Credential Watch](docs/banner.svg)

A leaked-credential exposure watch and reset chase register
for firms (IDEA #52 in the OVIA income-ideas programme).
Staff and executive mailboxes surface in third-party
breaches and combolists, insurers and enterprise clients now
ask how leaked credentials are watched, and at most firms
the honest answer is that nobody watches them at all. The
watch holds every enrolled address in one living register,
matches it against breach-corpus exports, opens an exposure
record the day a match lands, and chases the reset until a
password reset and a fresh second factor are both confirmed.
The artifacts the work needs are a **dated register** per
firm (addresses under watch, exposures opened and closed,
resets confirmed, days each exposure stayed open,
former-staff addresses still circulating) and a **reset
chase list draft**, one entry per open exposure, ready for
one human approval.

Pure Python standard library. Local only: files in, files
out, nothing is sent anywhere and no leak feed is called.

## Security discipline

The corpus format carries **credential types only, never
credential values**. A corpus row names the address, the
source, the date first seen, and the kind of credential
exposed (password, password_hash, token, other). It never
carries a password, and it never carries a hash of a real
password. The loader enforces the rule: a corpus file with a
column named like a credential value (password, passwd,
plaintext, cleartext, secret, hash and their kin) is refused
whole, with the column and the reason named in the error.
The tool never stores, prints or transmits any credential
value: none ever enters it.

## What it computes

| Output | Rule |
|---|---|
| Match | A corpus entry matches a watchlist address when the normalised addresses are equal (trimmed, lower-cased) |
| Duplicate merging | The same address in the same source with the same first-seen date counts once; merged rows union their credential types |
| Exposure record | One per matched address: sources, earliest first seen, credential types exposed |
| Escalation | An address exposed in more than one source is flagged as escalated |
| Former-staff listing | Exposures on addresses at status `former` are listed for closure of the account itself |
| Closure | An exposure closes only when the resets file confirms both a password reset and a fresh second factor; the close date is the later confirmation |
| Days open | Today minus first seen while open; close date minus first seen once closed |
| Chase stage | Counted from first seen: stage 1 alert (day 0 to 2), stage 2 chase (3 to 6), stage 3 escalation (7 to 13), stage 4 critical (14 and over) |

Discipline notes, documented in the code: one exposure per
address, so an address is never chased twice for the same
leak set. A reset without the second factor is recorded and
counted, and the exposure stays open: half a closure is not
a closure. Corpus entries that match no watchlist address
open nothing and are counted as unmatched, so a corpus full
of strangers produces a clean register, not noise. A
watchlist status outside the documented list (active,
former) is never guessed at: the address stays under watch
and keeps being matched, is counted as neither active nor
former, and the register names it as unrecognised. A corpus
entry with no readable date still opens an exposure; its
first seen and days open read unknown and its stage is the
alert stage.

## Input format

Watchlist CSV with a header row. Required columns:

```
address, firm, person_name, role, status, enrolled_date
```

- `address`: the email address under watch
- `firm`: the firm the address belongs to; rows are grouped
  by it, so one file can carry several firms
- `person_name`, `role`: as written in the source
- `status`: `active` or `former`
- `enrolled_date`: YYYY-MM-DD; may be blank

Corpus CSV, one file per breach-source export, several
files in one run. Required columns:

```
address, source, first_seen_date, credential_type
```

- `credential_type`: `password`, `password_hash`, `token` or
  `other`, the kind exposed, never a value (see the security
  discipline above)

Resets CSV. Required columns:

```
address, reset_confirmed_date, second_factor_confirmed_date
```

Either date may be blank; blank means that confirmation has
not landed. Several rows for one address merge, keeping the
earliest date of each kind.

## Run

```
python -m credential_watch samples/watchlist-sample.csv --corpus samples/corpus-sample.csv --resets samples/resets-sample.csv --out out --today 2026-12-14
python -m unittest discover -s tests -v
```

`--corpus` accepts several files. `--resets` may be omitted,
in which case nothing closes and every reset reads
unconfirmed. `--today` fixes the date the days-open counts
and chase stages are measured against (default: the real
current date). Per firm, the run writes
`register-<firm>-<date>.md`, `register-<firm>-<date>.json`
and `chase-<firm>-<date>.md` into the output directory, and
prints one corpus line plus one summary line per firm.

The sample data is fictional throughout: two firms, ten
addresses under watch, three fictional breach sources,
built to exercise every rule (a multi-source escalation at
the critical boundary, a reset confirmed with the second
factor still outstanding, one clean closure, two
former-staff addresses still circulating, and two corpus
entries on no watchlist).

## Honest limits

- Local corpus files only. No live leak feed, breach
  database or monitoring service is connected in this
  version: the corpus arrives as exports saved as CSV, and
  the watch is only as current as the newest export handed
  to it.
- Matching runs in Python over the local files in this
  version. A Rust high-throughput matcher is the named
  scale layer for combolist-scale corpora; it is not part
  of this build, and nothing here claims its throughput.
- Alerts and chase lists are drafts. A human approves each
  chase before anything leaves, and the suggested wording
  in EN, FR and ES is a starting text for the firm's own
  voice, not a sent message.
- The register reads the files it is given. An address
  missing from the watchlist is not watched; a source
  missing from the corpus exports cannot open an exposure;
  a confirmation missing from the resets file leaves the
  exposure open.
- Matching is by exact normalised address. Aliases, plus
  addressing, catch-all mailboxes and lookalike domains are
  not resolved in this version.
- Password policy, account and staffing decisions stay
  with the firm, never with the register. The register
  names the exposure and counts the days; the firm decides
  what happens to the account.
