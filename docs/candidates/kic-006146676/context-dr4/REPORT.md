# KIC 6146676: Gaia DR4 context checks

Date: 2026-12-12 (conventions and hashes updated 2026-12-13). Gaia DR4 (published 2 December 2026, 66 months of data) queried through the archive's asynchronous TAP service with `tools/dr4_context.py --star kic-006146676`, plus two one-off queries on the bright neighbour KIC 6146666 (made the same way). Every number below is in `results.json` or a file in `archive-proof/`; the manifest table at the end gives each file's SHA-256. Design: `docs/superpowers/specs/2026-12-12-gaia-dr4-context-check-design.md`. The DR3 study this extends is `../context/REPORT.md`.

Candidate: KIC 6146676 = Gaia DR3 2073896294004902272, which keeps the same source_id in DR4 (`dr3_neighbourhood`, probable_match). Signal: P = 40.29109 d, box depth 2165 ppm.

Conventions (updated 2026-12-13). Required eclipse depth uses the exact full-blend dilution, depth x (1 + 10^(0.4 dG)) with dG = G(neighbour) - G(candidate); a neighbour can mimic when that is at most 100 %, and brighter neighbours are assessed too (they need the shallowest eclipses). The co-moving verdict is the wide-binary test of El-Badry, Rix & Heintz (2021, MNRAS 506, 2269): parallaxes within 3 sigma combined, and proper-motion difference at most 0.44 (plx/mas)^1.5 (sep/arcsec)^-0.5 mas/yr (orbital motion) plus 2 sigma. The DR3 study's fixed limits (0.3 mas, 3 mas/yr) are kept in `results.json` as `comoving_dr3_limits` only to compare like for like.

## Summary

| Check | DR3 (`../context/`) | DR4 (this folder) | Verdict |
|---|---|---|---|
| Candidate astrometry | plx 3.2686 +- 0.0358 mas, pm (-12.35, -25.13) mas/yr, RUWE 0.945 | plx 3.2344 +- 0.0242 mas, pm (-12.37, -25.17) mas/yr, RUWE 0.964, astrometric_excess_noise 0, ipd_frac_multi_peak 0, blended 0 | Consistent; no sign of a companion in a baseline twice as long |
| Candidate in NSS tables | non_single_star 0 (flag only) | No row in nss_acceleration_astro, nss_two_body_orbit, nss_vim_fl, nss_multiple_orbits, nss_non_linear_spectro, nss_resolved_pair or optical_pair (looked up directly, not by flag) | No binary solution |
| Variability flag | not variable | NON_VARIABLE | Unchanged |
| Sources in the 30 arcsec cone | 18 (candidate + 17) | 18 (candidate + 17); 18 of 18 crossmatched to DR3 with probable_match; no duplicate pairs under 120 mas | Same field |
| Sources new in DR4 | n/a | None (one-to-one matching: crossmatch first, then nearest DR3 source within 1 arcsec at epoch 2016.0) | No unmodelled DR4 source near the candidate |
| Neighbours that could mimic by magnitude | 15 fainter, required eclipse 1.0 to 11.4 % (approximate form, fainter only) | All 17: the 15 fainter need 1.2 to 11.4 %, the two brighter 0.23 % (KIC 6146666) and 0.29 % (KIC 6146651) | Same sources; the exact dilution raises the near-equal-brightness cases, and the two brighter neighbours are now listed. Both are excluded as hosts below |
| Co-moving neighbours | none | none by the El-Badry et al. (2021) test, and none by the DR3 study's fixed limits | Unchanged |
| KIC-only source KIC 6146680 (3.99 arcsec, Kp 18.85) | no DR3 counterpart within 3 arcsec | no DR4 source within 2 arcsec of the KIC position; nearest is Gaia 2073896294004902144 (G 19.79) at 3.16 arcsec, as in DR3 | DR4 does not resolve it; still probably the same object as that G 19.79 source with a poor KIC position |

## The bright neighbour KIC 6146666 is a DR4 binary

The Kepler target whose pixels carry the candidate's KBonus light curve, KIC 6146666 (Gaia 2073896190925687296, G 12.82, 11.34 arcsec), has its DR4 astrometry from `nss_two_body_orbit` and is flagged VARIABLE. Its orbit (`archive-proof/nss_two_body_orbit_KIC6146666.csv`): solution type AstroSpectroSB1, P = 62.069 +- 0.058 d, e = 0.18 +- 0.08, inclination 105.5 +- 4.6 deg, significance 10.9, parallax 1.0601 +- 0.0074 mas.

This does not change the candidate's verdict:

- The period is not the candidate's: 62.069 / 40.291 = 1.541, not near 1, 2, 1/2 or 3/2 within the errors.
- The DR3 study already excludes KIC 6146666 as the source of the dip from its own Kepler PDCSAP light curve (-10.5 +- 9.4 ppm at the ephemeris; the on-target case excluded at > 200 sigma; `../context/REPORT.md` A.2).
- The pixel-level localisation (`../localisation/`) puts the dip on the candidate, not on KIC 6146666: the highest-S/N difference pixel is the candidate's in 16 of 16 usable quarters, and the S/N-box centroid is nearer the candidate in 16 of 16.

It is still worth one sentence in a paper: the PSF neighbour is a 62 d single-lined binary, so any 62 d or variability residual in the candidate's KBonus light curve would come from it.

## The other brighter neighbour

Gaia 2073896190925362816 = KIC 6146651 (G 15.13 in DR4, 25.28 arcsec, 6.35 Kepler px) is the only other source in the cone brighter than the candidate. Its DR4 astrometry is single-star (all_source_astrometry). The DR3 study excludes it as the host from its own KBonus light curve (`../context/REPORT.md` A.3). A brighter neighbour can mimic the dip on magnitude alone (it needs a 0.29 % eclipse), so it is excluded by the direct tests, not by brightness.

## What DR4 does not exclude

- Companions closer than Gaia resolves, or too faint to move the photocentre. RUWE 0.964 and no NSS solution over 66 months disfavour a bright companion at about 0.1 to 1 arcsec, not faint or very close ones. There is still no imaging, RV or spectroscopy.
- A blended eclipsing binary among the 17 neighbours on magnitude alone (every one could make the dip with an eclipse of at most 11.4 %). They rest, as in DR3, on the pixel localisation, the SAP/PSF depth ratio and their own light curves where they exist.

## Known DR4 issues that applied

- `non_single_star` misses some binary solution types: the NSS tables were queried directly by source_id.
- Null parallax for some NSS sources in `gaia_source`: not the case for KIC 6146666 (parallax present); the candidate's astrometry comes from all_source_astrometry.
- Duplicate pairs under 120 mas: none in this cone.
- DR4 positions are at epoch 2017.5; position matches to DR3 move DR4 back 1.5 yr by proper motion.
- The synchronous TAP queue was saturated; all queries ran as asynchronous jobs. A crossmatch written as a JOIN against all of `gaia_source` was ABORTED by the archive and was replaced by a query on the cone's source ids.

## Archive proof

| Query | Bytes | SHA-256 (first 12) |
|---|---|---|
| dr4_cone | 4513 | a6903438f7cb |
| dr3_cone | 3321 | b006c968bed4 |
| xmatch | 1562 | 441a2d745cc7 |
| dr4_candidate | 3336 | 816d1b9f8693 |
| nss_acceleration_astro | 1107 | 58074165b768 |
| nss_two_body_orbit | 2027 | bfa985df5c5e |
| nss_vim_fl | 442 | 2b608ccbcba2 |
| nss_multiple_orbits | 2316 | 57486b7711fd |
| nss_non_linear_spectro | 902 | a5e36298c382 |
| nss_resolved_pair | 2033 | f3c3369cb7f7 |
| optical_pair | 71 | 5fc11c57c5ca |
| nss_two_body_orbit_KIC6146666 | 3861 | 55b9409e5f4b |
| dr4_KIC6146666 | 155 | be129c90648a |

The NSS files for the candidate hold only the column header (no row). The 2026-12-13 rerun returned the same rows as 2026-12-12 in a different order, hence the new hashes for the three cone files. Full hashes and the ADQL of each query are in `archive-proof/manifest.json`.
