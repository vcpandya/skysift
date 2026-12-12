# Gaia DR4 versus DR3 for the two SkySift candidates

Date: 2026-12-12 (updated 2026-12-13: exact dilution for required eclipse depths, brighter neighbours assessed, El-Badry et al. 2021 co-moving test). Sources: `kic-006146676/context-dr4/REPORT.md` and `kic-006699887/context-dr4/REPORT.md`.

## KIC 6146676

| Check | DR3 | DR4 | Changed? |
|---|---|---|---|
| Parallax (mas) | 3.2686 +- 0.0358 | 3.2344 +- 0.0242 | No (within 1 sigma combined) |
| RUWE | 0.945 | 0.964 | No |
| Binary solution | flag 0 | none in seven NSS / pair tables | No |
| Sources in 30 arcsec | 18 | 18, all crossmatched | No |
| New sources | n/a | none | No |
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
| New sources | n/a | none | No |
| Neighbours that can mimic by magnitude | 18 fainter | 18 fainter + 1 brighter (excluded by the pixel test) | No (convention now counts brighter neighbours) |
| High-RUWE neighbour 2077554811556745344 | 7.77 | 6.26 | No (still excluded by the pixel test) |

## Does DR4 change a verdict?

No. Over a baseline about twice as long as DR3, neither candidate shows astrometric signs of a companion, neither has a non-single-star solution, and DR4 resolves no new source within 30 arcsec of either star, so the KBonus PSF model (built on DR3) is not missing a Gaia source there. The one new fact is that KIC 6146666, the bright Kepler target next to KIC 6146676, is a 62 d single-lined binary; its own Kepler light curve and the pixel localisation already exclude it as the source of the 40.29 d dip.

Two gaps DR4 cannot close: companions closer or fainter than Gaia detects (high-resolution imaging would test them), and, for KIC 6699887, the G 16.37 neighbour at 28.4 arcsec that the dossier's pixel test does not list.
