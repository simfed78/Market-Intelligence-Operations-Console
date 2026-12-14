# Automatic SPX map — dashboard 4C

Research only. This is a read-only display bridge, not a live feed, a signal
engine or a new collection schedule. It does not modify the historical
warehouse or recalculate any expected move.

## Existing producer (10:00 Europe/Rome, weekdays)

Extend the existing "Sincronizza Auction Map SPX" automation, preserving
its PineScript/TXT updates. Use the actual latest corrected report, not a
reconstruction or a remembered number. On the Mac save the original report
JSON or existing warehouse record array atomically to the private path
`~/Documents/TRADING DESK/data/cache/spx_map_latest.json` (override locally
with `TRADING_DESK_SPX_MAP_FILE`). Keep the original timestamps and quality;
never downgrade the most recent snapshot to an older one. Never commit
this original file or any private warehouse contents.

The original report format (instrument, series, session_date, acquired_at,
expected_moves, full_chain, zero_dte, jpm_collar, volatility) is supported
directly. A report remains UNVERIFIED; no missing observed/available time
is fabricated. Each provider's full-chain levels are separately labelled;
anchors and bounds are not recomputed. Missing and zero placeholder
levels are omitted. Volatility index readings and net GEX are not SPX
price levels and are not mixed into the price-level table.

## Public dashboard producer

Only when documented redistribution rights AND observation chronology
are established, create a separately reviewed, minimal public snapshot
at `exports/research/spx_map_latest.json` on the existing `research-data`
branch of the dashboard repository. Do not copy the full original report,
private warehouse, raw proprietary feed, account data or credentials.
A user's access to a source does not establish redistribution permission.

Use `src.intelligence.spx_map_feed.public_document(record)` and
`validate_public(document)`. The record must be one SPX PREMARKET_MAP
warehouse-shaped record containing exactly source, instrument, series,
observed_at, available_at, acquired_at, quality, payload. The payload
contains exactly session_date (ISO date) and levels (1–100). Each level
contains exactly label, group, value (positive finite SPX price),
enabled (true), source, rights_basis and rights_reference.
Allowed groups are Daily, Weekly, Monthly, Quarterly, Yearly, 0DTE,
Full chain, Volatility, Reference, JPM collar, Other.
Rights basis must be one of public_domain, independently_calculated,
redistribution_authorized, with documentary reference checked by the
producer. This attestation and digest are not independent legal review
or proof of source authenticity. In particular do not assume data from
a proprietary analytics provider can be redistributed merely because
it was reported in a prior conversation.

Use actual observation/acquisition times, timezone-aware. VALID requires
observed <= available <= acquired <= published; UNVERIFIED may lack
available_at, but observed_at cannot be invented. If any essential
provenance is missing, keep the full report private. Only publish an
approved subset, and preserve the previous feed when no new qualified
levels exist. Read existing file before update and reject an older
session/acquisition; verify written content afterward. Do not create
a new scheduled task or publish any code change from this routine.

The public reader is pinned to the existing repository's research-data
URL, uses a five-second timeout and 256 KB cap, verifies strict schema
and digest, and never opens a local private file on Cloud. It caches
reads for five minutes and retains the most recent accepted automatic
map in the current browser session on a feed outage. The refresh button
clears the read cache. A new browser session during an outage can
still have no map. Historical, unverified and future maps cannot
authorize an entry. Manual upload is an optional session-only fallback.

## Validation

Tests use synthetic fixtures; no market levels or proprietary archive
data are committed. The source report from 11 December 2026 has
UNVERIFIED quality, missing observation/availability timestamps and
unconfirmed redistribution rights; it is not eligible for public
publication as-is. The dashboard can read such a report privately.
No public feed file is created by the code deployment alone.


## Personal encrypted feed — unverified observations are visible

The dashboard repository is publicly readable. To avoid exposing the
original derived report as plaintext, publish a separately encrypted
report to `exports/research/spx_map_private.enc.json` on research-data.
This does not require independent point-in-time qualification: the
reader explicitly preserves UNVERIFIED. It does not publish raw
provider feeds, private warehouse, account positions or credentials.

The producer runs:

    python -m src.intelligence.spx_private_feed --input REPORT.json --output SEALED.json

The module uses the pinned recipient public key, X25519, HKDF-SHA256 and
AES-256-GCM. Only date and acquisition timestamp are visible in the
envelope; authenticated metadata prevents accidental changes. The producer
must compare the existing envelope's session and acquisition time before
publishing, and must verify the saved envelope after the write. Never
commit the unlock key, the plaintext report or a decrypted copy. Do not
put the key in an automation prompt. No new job is needed. The producer
must respect source terms for personal use; do not ingest unrelated private
data or raw protected market feeds.

The user enters their personal unlock code in SPX intraday once per
Streamlit session. The hosting server decrypts for that session; encrypted
bytes alone can be globally cached. This is report-level confidentiality,
not an authentication layer for the whole application. A visitor without
the key cannot decrypt the report; the key must be kept private. The
lock button discards the session's key and last decrypted map. New
sessions require re-entry. No broker or API credential is required.
Unverified levels may be consulted, never promoted to qualified trades
or historical backtest inputs. Public, reviewed subset remains optional.
