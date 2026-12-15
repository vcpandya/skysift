# KIC 6146676: Roman WFI F146 context check

Date: 2026-12-14. Public Roman commissioning images (program 1087, filter F146, observed 2026-11-03, data release of
2026-12-08 at MAST) analysed with `.venv-roman/Scripts/python.exe tools/roman_context.py --star kic-006146676`; the
analysis functions are `tools/roman_psf.py` (tested in `tests/unit/test_roman_psf.py`). Every number below is in
`results.json`; the figure is `residuals.png`. Question asked: is the Gaia DR4 all-source detection 2073896294007240960
(0.753 arcsec, PA 302.9 deg at epoch 2017.5, G 21.17, flagged spurious by ESA: `../context-dr4/REPORT.md`) a real
source?

## Answer

Probably yes. A point source is found 0.727 arcsec from the target at PA 313.9 deg, 5.7 to
5.9 mag fainter in F146 (about AB 20.7), in two independent 28 s exposures on two detectors (WFI06 and WFI07, at the same roll angle, so the saturated-star comparison rather than the second exposure is the artefact test). The level-3 coadd contains only the WFI07 exposure at the target (context bit 4), so its 6.2 sigma is not independent support. An independent PSF-free re-measurement (2026-12-15: azimuthal-profile subtraction, matched filter and aperture photometry against 56 to 111 saturated stars) finds the same position in both exposures at significance 5.9 and 2.7 and a contrast of 6.1 +/- 0.3 mag, and also calls it probable. By
the rule fixed before the run (at least 5 sigma against the empirical null in two independent exposures,
`tools.roman_psf.verdict`) its formal verdict is `single_exposure`, since the second exposure gives 4.4 sigma, so this
report calls it probable, not confirmed. Whether it is bound to the target or a background star is not decided: the
Roman position lies 0.14 arcsec from both predictions, and Gaia's position for it carries an error above 100 mas.

| Image | Empirical S/N | Fit S/N | Sep (arcsec) | PA (deg) | Contrast (mag) | Leave-one-out max ratio | Saturated stars: false-alarm fraction |
|---|---|---|---|---|---|---|---|
| WFI06 exposure 017_0001 (0.108 arcsec px) | 5.55 | 14.95 | 0.726 | 314.1 | 5.72 | 0.00127 (10 stars) vs 0.0052 | 0.000 (33 stars) |
| WFI07 exposure 018_0002 (0.109 arcsec px) | 4.41 | 15.14 | 0.727 | 313.7 | 5.88 | 0.00125 (17 stars) vs 0.0044 | 0.042 (24 stars) |
| Coadd 018 (0.055 arcsec px, not independent) | 6.20 | 10.11 | 0.733 | 313.3 | 5.93 | 0.00181 (35 stars) vs 0.0043 | n/a (no flagged pixels in a coadd) |

The two exposures agree on the position to 0.001 arcsec in separation and 0.4 deg in angle. The source sits on no
flagged pixel and 9.7 coadd pixels off the detector column through the target, so it is not charge bleeding from the
saturated core.

## Method

- Images: every level-2 exposure that covers the star (two) and the deepest level-3 coadd (which at this target contains only the WFI07 exposure), found by a MAST CAOM
  cone search. The target's core is saturated (DQ bit 2) in both exposures, and it is absent from the pipeline's source
  catalogue (the catalogue lists no source within 3.4 arcsec of it), so a catalogue-based check cannot see anything
  near it.
- PSF: the median of isolated (more than 3 arcsec to the nearest catalogue source), unflagged field stars of AB 13.5 to
  17.5 with half-light radius 0.14 to 0.22 arcsec, each recentred on its light centroid, built separately in each image
  from that image's own pixels.
- Target fit: one point source and a flat background to the pixels within 1.4 arcsec, leaving out DO_NOT_USE and
  SATURATED pixels (jump-flagged pixels are kept: the ramp fit corrects them); in the coadd a 0.12 arcsec core is masked
  since the coadd carries no saturation flag.
- The close source: forced photometry where a stationary background star and a bound companion would each be at the
  image epoch, then a free two-source fit started at the first.
- Artefact tests at the measured offset: (1) the same subtraction around every reference star with a leave-one-out PSF,
  (2) around saturated field stars whose central flux is within a factor 4 of the target's (fits that drift more than
  1 pixel are dropped: those are cosmic rays and blends, not stars). The target passes when its ratio exceeds every
  leave-one-out value and fewer than 5 % of at least 10 saturated stars leave as much.
- Significance: the fit's own S/N (covariance scaled by the reduced chi-squared) understates correlated residuals, so
  the verdict uses the smaller of it and the empirical S/N, the robust z-score of the target's ratio against the
  saturated comparison stars at the same offset.

## Bound or background?

| Hypothesis | Predicted at 2026.84 | Distance from the Roman position |
|---|---|---|
| Stationary background star (target moves by pm -12.37, -25.17 mas/yr) | 0.826 arcsec, PA 321.3 | 0.14 arcsec |
| Companion moving with the target | 0.753 arcsec, PA 302.9 | 0.14 arcsec |
| Measured (mean of the two exposures) | 0.727 arcsec, PA 313.9 | |

Gaia's position rests on 2 transits with a position error above 100 mas (quality_flag 21), so a 0.14 arcsec difference
does not separate the two. A second Roman epoch, or speckle or adaptive-optics imaging, would.

## Sensitivity (5 sigma, mag fainter than the target, from the ring scatter of the matched-filter residual)

| Separation (arcsec) | 0.3 | 0.4 | 0.5 | 0.6 | 0.75 | 0.9 | 1.1 |
|---|---|---|---|---|---|---|---|
| WFI06 | 1.0 | 2.1 | 3.1 | 4.1 | 5.2 | 5.6 | 6.1 |
| WFI07 | 1.0 | 1.7 | 2.7 | 3.9 | 4.9 | 5.6 | 6.0 |
| Coadd | 2.9 | 3.7 | 4.7 | 5.7 | 6.6 | 6.9 | 7.6 |

The ring scatter includes the six diffraction spikes, so these limits are conservative between spikes, where the source
sits; that is why its empirical S/N exceeds what the curve alone implies. A saturated core limits the single exposures
inside about 0.5 arcsec.

## What it means for the candidate

The 40.29 d dip (2165 ppm) would need an eclipse of about 20 % on this source (`../context-dr4/REPORT.md`, exact
dilution with G 21.17 against G 16.26). Kepler pixels (3.98 arcsec) cannot separate it from the target, so neither
SkySift's pixel localisation nor an independent centroid test excludes it. The false-positive analysis has to include it
as a known star. `tools/triceratops_check.py` was rerun with it added (20 runs of 10^6 draws, inputs and result in `triceratops/`): FPP 0.072 (16th to 84th percentile 0.063 to 0.084) against 0.073 without it, NFPP 0.019 against 0.020, pixel-excluded FPP 0.055. The scenarios placed on the source carry a probability of 3.5e-9 in the run nearest the median, so including it leaves the total unchanged. The dossier store was not changed.

## Caveats

- Commissioning data, pipeline romancal 1.2.0, one epoch. STScI recommends commissioning datasets from its list; program
  1087 was used as served.
- The two exposure files are 0.8 % smaller than the size MAST lists for them (207 285 100 against 208 995 811 bytes and
  207 575 787 against 208 859 786), as are the two of KIC 6699887, while both coadds match exactly; each file opens and
  every array reads, so this is most likely a size field that predates compression. The SHA-256 of each file as
  analysed is in `archive-proof/manifest.json`.
- The PSF comes from unsaturated stars and the target is saturated; the saturated-star comparison is there for that
  reason, and it is where the second exposure is weakest (false-alarm fraction 0.042 against the 0.05 threshold).
- Colour: the coadd zero point from 35 reference stars (`docs/paper/f146_zeropoint.py`, which reproduces KIC 6699887's catalogue AB of 15.50) puts the target at F146 AB 14.75 and the source at 20.68, so G - F146(AB) is 1.51 for the M1V target and 0.49 for the source. A bound main-sequence companion 5 mag fainter would be redder than the target, not bluer, so the colour favours a background star (or a white dwarf companion). It rests on a G that ESA flags as unreliable.

## Archive proof

| File | Bytes | SHA-256 (first 12) | Committed |
|---|---|---|---|
| mast_cone_roman.json | 4 904 | fc7cc5045361 | yes |
| mast_products.json | 14 494 | c893544e43d6 | yes |
| r01087_p_v02035001001018_298p42x45y52_f146_cat.parquet | 1 240 776 | 4e796ad04743 | yes |
| r0108702035001001017_0001_wfi06_f146_cal.asdf | 207 285 100 | 71f59cb03750 | no (cache `data/roman/`) |
| r0108702035001001018_0002_wfi07_f146_cal.asdf | 207 575 787 | 0d8e52883412 | no (cache) |
| r01087_p_v02035001001018_298p42x45y52_f146_coadd.asdf | 473 642 156 | df3b1f8e2dd8 | no (cache) |

MAST URIs for the image files are in the manifest; `tools/roman_context.py` downloads any that are missing.
