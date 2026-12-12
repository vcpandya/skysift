# KIC 6699887: Gaia DR4 context checks

Date: 2026-12-12 (conventions and hashes updated 2026-12-13). Gaia DR4 (published 2 December 2026, 66 months of data) queried through the archive's asynchronous TAP service with `tools/dr4_context.py --star kic-006699887`. Every number below is in `results.json` or a file in `archive-proof/`; the manifest table at the end gives each file's SHA-256. Design: `docs/superpowers/specs/2026-12-12-gaia-dr4-context-check-design.md`. This star had no hand-built DR3 context folder; the DR3 values below come from `archive-proof/dr3_cone.csv` (queried today) and the dossier (`docs/dossiers/kic-006699887/`).

Candidate: KIC 6699887 = Gaia DR3 2077554781499350144, which keeps the same source_id in DR4 (`dr3_neighbourhood`, probable_match). Signals: 15.114 d (box depth 1159.86 ppm) and 47.691 d (993.06 ppm).

Conventions (updated 2026-12-13). Required eclipse depth uses the exact full-blend dilution, depth x (1 + 10^(0.4 dG)) with dG = G(neighbour) - G(candidate); a neighbour can mimic when that is at most 100 %, and brighter neighbours are assessed too (they need the shallowest eclipses). The co-moving verdict is the wide-binary test of El-Badry, Rix & Heintz (2021, MNRAS 506, 2269): parallaxes within 3 sigma combined, and proper-motion difference at most 0.44 (plx/mas)^1.5 (sep/arcsec)^-0.5 mas/yr (orbital motion) plus 2 sigma. The DR3 study's fixed limits (0.3 mas, 3 mas/yr) are kept in `results.json` as `comoving_dr3_limits` only to compare like for like.

## Summary

| Check | DR3 | DR4 | Verdict |
|---|---|---|---|
| Candidate astrometry | plx 1.1640 +- 0.0324 mas, pm (-2.74, -13.05) mas/yr, RUWE 1.087 | plx 1.1342 +- 0.0227 mas, pm (-2.75, -13.01) mas/yr, RUWE 1.049, astrometric_excess_noise 0.096 mas, ipd_frac_multi_peak 0, blended 0 | Consistent; no sign of a companion |
| Candidate in NSS tables | non_single_star 0 (flag only) | No row in any of the seven NSS / pair tables (looked up directly) | No binary solution |
| Variability flag | not variable | NON_VARIABLE | Unchanged |
| Sources in the 30 arcsec cone | 20 | 20; 19 crossmatched with probable_match, the 20th matched by position; no duplicate pairs under 120 mas | Same field |
| Sources new in DR4 | n/a | None | No unmodelled DR4 source near the candidate |
| Neighbours that could mimic by magnitude | (dossier) | All 19 for both signals. Shallowest: the brighter Gaia 2077554781499349120 (0.16 % / 0.14 %); among the 18 fainter, Gaia 2077554815859091072 (0.25 % / 0.21 %) | Unchanged from DR3 magnitudes |
| Co-moving neighbours | (dossier) | none by the El-Badry et al. (2021) test, and none by the DR3 study's fixed limits | None |

## Neighbours worth naming

- Gaia 2077554781499349120 (G 15.11, 9.62 arcsec, brighter than the candidate, required eclipse 0.16 % / 0.14 %): the neighbour that needs the shallowest eclipse. Single-star astrometry, RUWE 0.976. The dossier's pixel-level test excludes it (exclusion probability about 1e-236 in `dossier.html`, more than 5.9 sigma in every season).
- Gaia 2077554811556745344 (G 16.96, 18.45 arcsec, required eclipse 0.34 % / 0.29 %): RUWE 6.26 in DR4 (7.77 in DR3), so very likely an unresolved binary itself, but with no NSS solution and single-star astrometry. The dossier's difference images exclude it at 10.7 sigma. DR4 confirms the high RUWE; it adds nothing that changes the exclusion.
- Gaia 2077554815859091072 (G 16.37, 28.42 arcsec = 7.1 Kepler px, required eclipse 0.25 % / 0.21 %): the fainter neighbour that needs the shallowest eclipse. It is not in the dossier's list of difference-image exclusions. This is true in DR3 as well, so DR4 does not change it, but a paper should say how a source 7 px away is excluded (PSF photometry assigns little of its light to the candidate at that distance; its own KBonus light curve, if one exists, would test it directly).
- Gaia 2077554815859089536 (G 17.43, 24.26 arcsec): astrometry from the source-environment analysis (no RUWE), crossmatched to its own DR3 id with probable_match (0.24 mas). Not new.
- Gaia 2077554815853755392 (G 20.53, 18.34 arcsec): the one source matched to DR3 by position. It keeps its DR3 source_id, but its crossmatch row has probable_match false because DR3 gives it no G magnitude or BP-RP (`archive-proof/dr3_cone.csv`). It is not new in DR4. Whether the KBonus PSF model, built on DR3, included a source with no DR3 G magnitude is not tested here; at G 20.53 (dG 4.29) it would need an eclipse of 6.1 % / 5.2 % to make the dip.

## What DR4 does not exclude

- Companions closer than Gaia resolves, or too faint to move the photocentre. RUWE 1.049 and no NSS solution disfavour bright companions at about 0.1 to 1 arcsec, not faint or very close ones.
- Blended eclipsing binaries among the neighbours on magnitude alone; they rest on the pixel-level tests in the dossier.

## Known DR4 issues that applied

As for KIC 6146676 (`../../kic-006146676/context-dr4/REPORT.md`): NSS tables queried directly, epoch 2017.5 moved back to 2016.0 for position matches, duplicates under 120 mas collapsed (none here), asynchronous jobs only.

## Archive proof

| Query | Bytes | SHA-256 (first 12) |
|---|---|---|
| dr4_cone | 5043 | 69426c006d05 |
| dr3_cone | 3582 | 2861699f9642 |
| xmatch | 1828 | 1e30adb51fe3 |
| dr4_candidate | 3324 | cb09765e79c4 |
| nss_acceleration_astro | 1107 | 58074165b768 |
| nss_two_body_orbit | 2027 | bfa985df5c5e |
| nss_vim_fl | 442 | 2b608ccbcba2 |
| nss_multiple_orbits | 2316 | 57486b7711fd |
| nss_non_linear_spectro | 902 | a5e36298c382 |
| nss_resolved_pair | 2033 | f3c3369cb7f7 |
| optical_pair | 71 | 5fc11c57c5ca |

The NSS files hold only the column header (no row). The 2026-12-13 rerun returned the same rows as 2026-12-12 in a different order, hence the new hashes for the three cone files. Full hashes and the ADQL of each query are in `archive-proof/manifest.json`.
