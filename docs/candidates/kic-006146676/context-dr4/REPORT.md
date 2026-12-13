# KIC 6146676: Gaia DR4 context checks

Date: 2026-12-12 (conventions and hashes updated 2026-12-13; all-source tables added 2026-12-13). Gaia DR4 (published 2 December 2026, 66 months of data) queried through the archive's asynchronous TAP service with `tools/dr4_context.py --star kic-006146676`, plus two one-off queries on the bright neighbour KIC 6146666 (made the same way). Every number below is in `results.json` or a file in `archive-proof/`; the manifest table at the end gives each file's SHA-256. Design: `docs/superpowers/specs/2026-12-12-gaia-dr4-context-check-design.md`. The DR3 study this extends is `../context/REPORT.md`.

Candidate: KIC 6146676 = Gaia DR3 2073896294004902272, which keeps the same source_id in DR4 (`dr3_neighbourhood`, probable_match). Signal: P = 40.29109 d, box depth 2165 ppm.

Conventions (updated 2026-12-13). Required eclipse depth uses the exact full-blend dilution, depth x (1 + 10^(0.4 dG)) with dG = G(neighbour) - G(candidate); a neighbour can mimic when that is at most 100 %, and brighter neighbours are assessed too (they need the shallowest eclipses). The co-moving verdict is the wide-binary test of El-Badry, Rix & Heintz (2021, MNRAS 506, 2269): parallaxes within 3 sigma combined, and proper-motion difference at most 0.44 (plx/mas)^1.5 (sep/arcsec)^-0.5 mas/yr (orbital motion) plus 2 sigma. The DR3 study's fixed limits (0.3 mas, 3 mas/yr) are kept in `results.json` as `comoving_dr3_limits` only to compare like for like.

## Summary

| Check | DR3 (`../context/`) | DR4 (this folder) | Verdict |
|---|---|---|---|
| Candidate astrometry | plx 3.2686 +- 0.0358 mas, pm (-12.35, -25.13) mas/yr, RUWE 0.945 | plx 3.2344 +- 0.0242 mas, pm (-12.37, -25.17) mas/yr, RUWE 0.964, astrometric_excess_noise 0, ipd_frac_multi_peak 0, blended 0 | Consistent; no sign of a companion in a baseline twice as long |
| Candidate in NSS tables | non_single_star 0 (flag only) | No row in nss_acceleration_astro, nss_two_body_orbit, nss_vim_fl, nss_multiple_orbits, nss_non_linear_spectro, nss_resolved_pair or optical_pair (looked up directly, not by flag) | No binary solution |
| Variability flag | not variable | NON_VARIABLE | Unchanged |
| Sources in the 30 arcsec cone | 18 (candidate + 17) | 18 (candidate + 17); 18 of 18 crossmatched to DR3 with probable_match; no duplicate pairs under 120 mas | Same field |
| Sources new in DR4 | n/a | None (one-to-one matching: crossmatch first, then nearest DR3 source within 1 arcsec at epoch 2016.0) | No unmodelled `gaia_source` source near the candidate |
| Sources outside gaia_source (DR4 all-source tables) | n/a | 10 in the cone with in_gaia_source false: 7 flagged spurious by ESA, 1 lost duplicate pairing, 2 unflagged (14.63 and 24.64 arcsec, G 21.2, required eclipse 21 % and 20 %) | None of the unflagged needs a shallow eclipse; the 0.75 arcsec source is flagged spurious but not excluded (below) |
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

## Sources outside gaia_source

DR4 publishes, beside the main catalogue, all-source tables (`all_source_astrometry`, `all_source_photometry`) that keep every detection, including one-off and spurious ones; their `in_gaia_source` is false. The checks above use `gaia_source` only, so these sources were not in the neighbour table until this section was added (2026-12-13). Peter Hill's independent cross-check (doi:10.5281/zenodo.25108445) found the closest of them first. Each source carries ESA's `quality_flag` and `spurious_class` (data model 25.2.1), decoded in `results.json` (`all_source_only`), and one status: `duplicate` (lost a duplicate pairing, so another source carries its light), else `flagged_spurious` (ESA's spurious-candidate bit or any spurious_class reason), else `unflagged`.

| Source | Sep (arcsec) | G | Required eclipse | Status | ESA flags |
|---|---|---|---|---|---|
| 2073896294007240960 | 0.75 | 21.17 | 20.2 % | flagged_spurious | position error > 100 mas, < 5 transits, spurious candidate; on a bright-source spike pattern; 2-parameter solution, 2 transits |
| 2073896190928028288 | 10.45 | 21.10 | 18.9 % | flagged_spurious | single observation |
| 2073896294007248512 | 12.75 | 22.96 | 104 % | flagged_spurious | attitude gaps, no AGIS solution, single observation |
| 2073896190927719040 | 13.48 | 20.57 | 11.7 % | duplicate | lost duplicate pairing (28 transits, 18 visibility periods) |
| 2073896293999224704 | 14.63 | 21.22 | 21.1 % | unflagged | position error > 100 mas, 4 transits, 2-parameter solution |
| 2073896190928035584 | 15.25 | 22.56 | 71.9 % | flagged_spurious | single observation |
| 2073896294006091136 | 17.37 | 22.64 | 77.4 % | flagged_spurious | single observation |
| 2073896293999233536 | 24.64 | 21.18 | 20.3 % | unflagged | 5 transits, 2-parameter solution |
| 2073896225286715648 | 24.80 | 22.13 | 48.3 % | flagged_spurious | single observation |
| 2073896225281820416 | 26.71 | 22.21 | 52.1 % | flagged_spurious | single observation |

The 0.75 arcsec source is the only one close enough to matter for the centroid tests. ESA marks it a spurious candidate on the spike pattern of a bright source, with 2 detections, no parallax or proper motion and a position error above 100 mas; to make the 2165 ppm dip it would need a 20 % eclipse. It is most likely an artefact, but 0.75 arcsec is a fifth of a Kepler pixel, so neither the pixel localisation here nor Peter's centroid test can exclude it. The two unflagged sources (14.6 and 24.6 arcsec) are faint detections with 4 and 5 transits that would each need a 20 % eclipse; they rest on the pixel localisation like the gaia_source neighbours.

## What DR4 does not exclude

- Companions closer than Gaia resolves, or too faint to move the photocentre. RUWE 0.964 and no NSS solution over 66 months disfavour a bright companion at about 0.1 to 1 arcsec, not faint or very close ones. There is still no imaging, RV or spectroscopy.
- The 0.75 arcsec all-source detection 2073896294007240960 (flagged spurious, would need a 20 % eclipse). High-resolution imaging is the clean test. Update 2026-12-14: Roman F146 finds a source at 0.727 arcsec, PA 314, 5.8 mag fainter, at 5.6 and 4.4 sigma in two independent exposures; probably real, bound or background undecided (`../context-roman/REPORT.md`).
- A blended eclipsing binary among the 17 neighbours on magnitude alone (every one could make the dip with an eclipse of at most 11.4 %). They rest, as in DR3, on the pixel localisation, the SAP/PSF depth ratio and their own light curves where they exist.

## Known DR4 issues that applied

- `non_single_star` misses some binary solution types: the NSS tables were queried directly by source_id.
- Null parallax for some NSS sources in `gaia_source`: not the case for KIC 6146666 (parallax present); the candidate's astrometry comes from all_source_astrometry.
- Duplicate pairs under 120 mas: none in this cone.
- Spurious and partial detections live outside `gaia_source`: the all-source tables were queried and every source reported with ESA's flags, not filtered out.
- DR4 positions are at epoch 2017.5; position matches to DR3 move DR4 back 1.5 yr by proper motion.
- The synchronous TAP queue was saturated; all queries ran as asynchronous jobs. A crossmatch written as a JOIN against all of `gaia_source` was ABORTED by the archive and was replaced by a query on the cone's source ids.

## Archive proof

| Query | Bytes | SHA-256 (first 12) |
|---|---|---|
| dr4_cone | 4513 | 6a551080b065 |
| dr3_cone | 3321 | 80784be41cb7 |
| xmatch | 1562 | a342bdd30b13 |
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
| all_source_cone | 2690 | 3f146d3f6fab |
| all_source_phot | 469 | 1b7297e2e51b |

The NSS files for the candidate hold only the column header (no row). Both 2026-12-13 reruns returned the same rows as 2026-12-12 in a different order, hence the new hashes for the three cone files. Full hashes and the ADQL of each query are in `archive-proof/manifest.json`.
