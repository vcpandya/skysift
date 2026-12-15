# KIC 6699887: Roman WFI F146 context check

Date: 2026-12-14. Same method, tool and data release as KIC 6146676 (`../../kic-006146676/context-roman/REPORT.md`,
which describes the method in full): `.venv-roman/Scripts/python.exe tools/roman_context.py --star kic-006699887`.
Question asked: are the two unflagged Gaia DR4 all-source detections inside the dossier's 0.79 arcsec non-exclusion
radius real (`../context-dr4/REPORT.md`)?

## Answer

No. Neither source is present in either independent exposure or in the coadd, at the position a background star would
have or the one a bound companion would have, while a source as faint as the Gaia magnitudes imply would be recovered at
high significance. Both Gaia detections, each with 2 matched transits in a single visibility period (a 2-parameter fit), were very likely spurious.

| Source (Gaia DR4, 2017.5) | Exposure 0001 S/N (background / comoving position) | Exposure 0002 | Coadd | Injected at 5 mag fainter, coadd S/N |
|---|---|---|---|---|
| 2077554781502414976 (0.465 arcsec, PA 318, G 20.78, dG 4.54) | -0.69 / -0.55 | 0.43 / 1.26 | -4.03 / -7.82 | 38.6 |
| 2077554815862153472 (0.557 arcsec, PA 48, G 21.56, dG 5.32) | -0.98 / -2.20 | 0.68 / 0.09 | -2.18 / -3.72 | 49.2 |

Negative values near the core are over-subtraction by the PSF; the noise they are measured against already includes
it, and an injected source adds to it, which is what the last column measures. The verdict of both is `not_detected`
(`tools.roman_psf.verdict`).

## Sensitivity (5 sigma, mag fainter than the target)

| Separation (arcsec) | 0.3 | 0.4 | 0.5 | 0.6 | 0.75 | 0.9 | 1.1 |
|---|---|---|---|---|---|---|---|
| WFI14 exposure 003_0001 | 3.5 | 4.4 | 5.2 | 5.9 | 6.9 | 7.6 | 8.4 |
| WFI14 exposure 003_0002 | 3.1 | 4.1 | 5.2 | 6.1 | 6.8 | 7.1 | 7.4 |
| Coadd (57 s, 0.055 arcsec px) | 4.2 | 5.5 | 6.8 | 7.5 | 7.8 | 8.5 | 8.8 |

At the two Gaia separations the coadd reaches about 6 to 7 mag in F146. Their G contrasts are 4.5 and 5.3 mag; for them
to hide, they would have to be at least 1.5 to 2 mag fainter relative to the target in F146 than in G, that is much
bluer than a K4V target, which is unlike a faint field star in the Galactic plane. A blue white dwarf or quasar is not
excluded by this argument alone.

## What it means for the candidate

The dossier's 0.79 arcsec radius remains the region Kepler pixels cannot exclude, but the two catalogued sources inside
it are not there, and Roman now limits any source in it: no point source brighter than about 5.5 mag fainter than the
target at 0.4 arcsec, 6.8 mag at 0.5 arcsec and 7.5 mag at 0.6 arcsec (coadd, 5 sigma). For the 15.114 d signal
(1160 ppm) a blended source must be within 7.3 mag of the target in the Kepler band to make the dip with a total
eclipse; the F146 contrast curve removes the brighter part of that range outside about 0.4 arcsec, with the band
difference set by the unknown colour of such a source; it is a constraint for the
false-positive analysis, not a validation.

## Caveats

As for KIC 6146676: commissioning data (romancal 1.2.0, one epoch); exposure files 0.8 % smaller than MAST's listed size
but fully readable (206 703 408 against 208 397 365 and 206 778 897 against 208 413 015 bytes); the target's core is
saturated in both exposures (DQ bit 2) and the PSF comes from unsaturated stars. The two exposures are on the same
detector (WFI14), dithered, so they are independent exposures but share a detector.

## Archive proof

| File | Bytes | SHA-256 (first 12) | Committed |
|---|---|---|---|
| mast_cone_roman.json | 4 900 | 2b0ecce49e6f | yes |
| mast_products.json | 14 490 | f368b9644a22 | yes |
| r01087_p_v02033001001003_294p42x55y49_f146_cat.parquet | 872 104 | cc6c18c7f8b8 | yes |
| r0108702033001001003_0001_wfi14_f146_cal.asdf | 206 703 408 | c109644a0eaa | no (cache `data/roman/`) |
| r0108702033001001003_0002_wfi14_f146_cal.asdf | 206 778 897 | 020795c0f583 | no (cache) |
| r01087_p_v02033001001003_294p42x55y49_f146_coadd.asdf | 502 513 748 | b13f50385cbd | no (cache) |
