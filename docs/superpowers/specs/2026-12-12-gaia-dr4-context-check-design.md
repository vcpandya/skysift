# Gaia DR4 context check for KIC 6146676 and KIC 6699887 (short design)

Date: 2026-12-12. Status: approved in conversation.

## Intent

Gaia DR4 (2 December 2026, 66 months) is the one check an outside vetter (Peter Hill) offered that the dossiers lack; they use DR3 only. A refereed paper is now the only route to ExoFOP (ExoFOP news 2026-08-19; RNAAS editorial, October 2026), so the companion and blend tests should use the newest catalogue. KBonus was built on the DR3 catalogue, so a neighbour first resolved in DR4 is an unmodelled blend in the light curve.

## Goals

- For each star: DR4 sources in the 30 arcsec cone; the candidate's DR4 RUWE and astrometric quality; a direct lookup of the candidate in the `gaiadr4.nss_*` tables; the sources new in DR4 (no DR3 counterpart), each with the eclipse depth it would need to produce the dip.
- Raw archive responses kept with URL, size and SHA-256 in `archive-proof/`, as in the DR3 context checks.
- A REPORT.md per star and a short DR3 versus DR4 comparison.

## Non-goals

- No change to the engine, dossier versions, fingerprints, dossiers or Zenodo records. Folding DR4 into the engine is a later decision, once the DR4 schema and known issues settle.

## Constraints (from the DR4 known issues page, read 2026-12-12)

- The `non_single_star` flag misses some binary solution types: query `nss_*` tables directly.
- About 3 million NSS sources have null parallax and proper motion in `gaia_source`; recover them from `nss_acceleration_astro` / `nss_two_body_orbit`.
- 118,920 duplicate pairs under 120 mas remain in `gaia_source`: collapse pairs below 120 mas before calling a source new.
- 942 spurious sources and wrong `matched` flags in `gaia_source_environment`: new sources from crowded-field or source-environment origin are reported as possible, not as blends.
- The DR4 to DR3 crossmatch has a known error (Gaia-CRF4 sources): confirm "new" by position against DR3 as well.
- The synchronous TAP queue is saturated (HTTP 503, 150 queued jobs): use asynchronous TAP jobs, with retry.

## Approaches

- A. Study scripts per star in `docs/candidates/<star>/context-dr4/`, same pattern as the DR3 `context/` scripts. Chosen: fast, cites cleanly, the known-issue workarounds are explained in prose.
- B. Engine feature in `stars.py` / `crosscheck.py` with tests. Deferred: changes dossier versions and fingerprints and would hard-code workarounds while ESA is still publishing corrections.

## Left to the builder

Exact column names (from the DR4 data model chapter 25), the DR3 match radius beyond the 120 mas duplicate rule, and the form of the comparison table.
