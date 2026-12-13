# Gaia DR4 versus DR3 for the two SkySift candidates

Date: 2026-12-12 (updated 2026-12-13: exact dilution for required eclipse depths, brighter neighbours assessed, El-Badry et al. 2021 co-moving test; all-source tables added). Sources: `kic-006146676/context-dr4/REPORT.md` and `kic-006699887/context-dr4/REPORT.md`.

## KIC 6146676

| Check | DR3 | DR4 | Changed? |
|---|---|---|---|
| Parallax (mas) | 3.2686 +- 0.0358 | 3.2344 +- 0.0242 | No (within 1 sigma combined) |
| RUWE | 0.945 | 0.964 | No |
| Binary solution | flag 0 | none in seven NSS / pair tables | No |
| Sources in 30 arcsec | 18 | 18, all crossmatched | No |
| New sources | n/a | none in gaia_source | No |
| Sources outside gaia_source | n/a | 10: 7 flagged spurious, 1 duplicate, 2 unflagged at 14.6 and 24.6 arcsec; the 0.75 arcsec source is flagged spurious | New, not excluded at 0.75 arcsec |
| Neighbours that can mimic by magnitude | 15 fainter | 15 fainter + 2 brighter (both excluded as hosts by direct tests) | No (convention now counts brighter neighbours) |
| KIC 6146680 resolved? | no | no | No |
| Bright neighbour KIC 6146666 | RUWE only | SB1 + astrometric orbit, P = 62.07 d | New information, not on the candidate |

## KIC 6699887

| Check | DR3 | DR4 | Changed? |
|---|---|---|---|
| Parallax (mas) | 1.1640 +- 0.0324 | 1.1342 +- 0.0227 | No |
| RUWE | 1.087 | 1.049 | No |
| Binary solution | flag 0 | none in seven NSS / pair tables | No |
| Sources in 30 arcsec | 20 | 20, 19 by crossmatch and 1 by position | No |
| New sources | n/a | none in gaia_source | No |
| Sources outside gaia_source | n/a | 13: 7 flagged spurious, 6 unflagged, two of them at 0.47 and 0.56 arcsec | New, inside the radius already left open |
| Neighbours that can mimic by magnitude | 18 fainter | 18 fainter + 1 brighter (excluded by the pixel test) | No (convention now counts brighter neighbours) |
| High-RUWE neighbour 2077554811556745344 | 7.77 | 6.26 | No (still excluded by the pixel test) |

## Does DR4 change a verdict?

No. Over a baseline about twice as long as DR3, neither candidate shows astrometric signs of a companion, neither has a non-single-star solution, and DR4's main catalogue (`gaia_source`) has no new source within 30 arcsec of either star, so the KBonus PSF model (built on DR3) is not missing a catalogued Gaia source there. The DR4 all-source tables do add faint, poorly measured detections (G 19.3 to 23.0) that `gaia_source` leaves out; most are flagged spurious by ESA, and none changes a verdict, but the closest ones cannot be excluded by Kepler pixels. The one new fact about a catalogued star is that KIC 6146666, the bright Kepler target next to KIC 6146676, is a 62 d single-lined binary; its own Kepler light curve and the pixel localisation already exclude it as the source of the 40.29 d dip.

Three gaps DR4 cannot close: companions closer or fainter than Gaia detects; the sub-arcsecond all-source detections (0.75 arcsec from KIC 6146676, flagged spurious; 0.47 and 0.56 arcsec from KIC 6699887, unflagged), where high-resolution imaging is the clean test for both (update 2026-12-14, Roman F146: the KIC 6146676 source is probably real, the two near KIC 6699887 are absent; `kic-00*/context-roman/REPORT.md`); and, for KIC 6699887, the G 16.37 neighbour at 28.4 arcsec that the dossier's pixel test does not list.
