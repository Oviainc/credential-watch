"""Credential Watch: Identifiants Fuites Veilles (IDEA #52 in
the OVIA income-ideas programme).

Reads a firm's watchlist of email addresses, one or more
breach-corpus exports and a resets file, and keeps the
exposure register the watch runs on: corpus entries matched
against the watchlist by normalised address, duplicate
entries from the same source merged, an exposure record
opened per matched address, accounts exposed in more than
one source escalated, former-staff addresses still appearing
listed for closure, and unconfirmed resets chased on a set
cadence until a reset and a fresh second factor are both
confirmed. Produces a dated register plus a reset chase list
per firm. Local only: files in, files out, nothing is sent
anywhere and no leak feed is called.

Security discipline: the corpus format carries credential
types only, never credential values. The loader refuses a
corpus file that carries a column named like a credential
value. The tool never stores, prints or transmits any
credential value: none ever enters it.
"""

__version__ = "0.1.0"
