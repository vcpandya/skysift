"""Pure image analysis for the Roman F146 context check (``tools/roman_context.py``): an empirical PSF from field stars,
point-source fits that ignore flagged pixels, the PSF-matched amplitude noise per separation (contrast curve),
injection-recovery, the leave-one-out and saturated-star artefact ratios, the proper-motion prediction that tells a
background star from a bound companion, and the detection verdict. Arrays in, numbers out: no file and no network, so
every rule here is tested on synthetic stars (tests/unit/test_roman_psf.py).

Conventions. A stamp is (2h+1) x (2h+1) pixels with the star near pixel (h, h); offsets (dx, dy) are in pixels from
that centre, x along columns. A PSF is normalised so its central 9 x 9 box sums to 1, and a fitted amplitude multiplies
that PSF, so two amplitudes give a contrast directly. Sky offsets are (east, north) in arcsec and position angles are
east of north."""
from __future__ import annotations

import math

import numpy as np
from scipy.ndimage import shift as _shift
from scipy.optimize import least_squares
from scipy.signal import fftconvolve

DO_NOT_USE, SATURATED, JUMP_DET = 1, 2, 4        # romancal dq bits; a jump is corrected in the ramp fit, so usable
DETECT_SNR = 5.0
NORM = 4                                         # the PSF's normalisation box is (2 NORM + 1) square


def bad_dq(q: np.ndarray) -> np.ndarray:
    """Pixels to leave out of a fit: DO_NOT_USE or SATURATED. A jump flag alone is kept."""
    return (np.asarray(q).astype(np.int64) & (DO_NOT_USE | SATURATED)) != 0


def shifted(psf: np.ndarray, dx: float, dy: float, h: int) -> np.ndarray:
    """The PSF moved by (dx, dy) pixels (cubic spline)."""
    return _shift(psf, (dy, dx), order=3, mode="constant")


def _box(a: np.ndarray, h: int) -> np.ndarray:
    return a[h - NORM:h + NORM + 1, h - NORM:h + NORM + 1]


def edge_background(st: np.ndarray) -> float:
    return float(np.nanmedian(np.r_[st[0], st[-1], st[:, 0], st[:, -1]]))


def recentre(st: np.ndarray, h: int, window: int = 3, iterations: int = 3) -> np.ndarray:
    """A field star's stamp with its edge background removed, moved so its light centroid (within a (2 window + 1)
    box, iterated) sits on (h, h), and normalised to the PSF box."""
    s = np.nan_to_num(np.asarray(st, float) - edge_background(st))
    ox = oy = 0.0
    k = np.arange(-window, window + 1)
    for _ in range(iterations):
        c = shifted(s, -ox, -oy, h)[h - window:h + window + 1, h - window:h + window + 1].clip(0)
        if c.sum() <= 0:
            break
        ox += float((c * k[None]).sum() / c.sum())
        oy += float((c * k[:, None]).sum() / c.sum())
    out = shifted(s, -ox, -oy, h)
    return out / _box(out, h).sum()


def build_psf(stamps: list[np.ndarray], h: int) -> np.ndarray:
    """The median of recentred field-star stamps, renormalised to the PSF box."""
    if not stamps:
        raise ValueError("no reference star for the PSF")
    p = np.median(np.asarray(stamps), axis=0)
    return p / _box(p, h).sum()


def fit_sources(img: np.ndarray, err: np.ndarray, use: np.ndarray, psf: np.ndarray, starts, h: int) -> dict:
    """Least-squares fit of len(starts) point sources (amplitude, dx, dy) and a flat background to the pixels in
    ``use``. Returns the sources, the residual, chi2, the number of pixels used and each amplitude's S/N from the
    covariance scaled by the reduced chi2 (so a PSF mismatch widens the errors instead of inflating the S/N)."""
    img = np.nan_to_num(np.asarray(img, float))
    e = np.where(np.isfinite(err) & (err > 0), err, 1.0)
    use = np.asarray(use, bool) & np.isfinite(err) & (err > 0)
    n = len(starts)

    def model(p):
        m = np.full(img.shape, p[-1])
        for i in range(n):
            a, dx, dy = p[3 * i:3 * i + 3]
            m = m + a * shifted(psf, dx, dy, h)
        return m

    p0 = [float(v) for s in starts for v in s] + [0.0]
    f = least_squares(lambda p: ((img - model(p)) / e)[use], p0)
    chi2 = float((f.fun ** 2).sum())
    dof = max(int(use.sum()) - len(p0), 1)
    cov = np.linalg.pinv(f.jac.T @ f.jac) * max(chi2 / dof, 1.0)
    sources = [tuple(float(v) for v in f.x[3 * i:3 * i + 3]) for i in range(n)]
    snr = [float(f.x[3 * i] / math.sqrt(cov[3 * i, 3 * i])) if cov[3 * i, 3 * i] > 0 else float("nan") for i in range(n)]
    return {"sources": sources, "background": float(f.x[-1]), "residual": img - model(f.x), "chi2": chi2,
            "n_used": int(use.sum()), "chi2_red": chi2 / dof, "flux_snr": snr}


def amplitude_map(res: np.ndarray, psf: np.ndarray) -> np.ndarray:
    """The PSF-matched amplitude a point source centred on each pixel would have (matched filter)."""
    return fftconvolve(np.nan_to_num(res), psf[::-1, ::-1], mode="same") / float((psf ** 2).sum())


def _radius(shape, centre, scale: float, h: int) -> np.ndarray:
    yy, xx = np.mgrid[-h:shape[0] - h, -h:shape[1] - h]
    return np.hypot(xx - centre[0], yy - centre[1]) * scale


def ring_noise(amp: np.ndarray, centre, scale: float, r: float, h: int, width: float | None = None,
               inner_mask: float = 0.0) -> float:
    """Robust (1.4826 MAD) scatter of the matched-filter amplitude in the ring at ``r`` arcsec: the noise a point
    source at that separation is measured against, spatially correlated residuals included."""
    rr = _radius(amp.shape, centre, scale, h)
    w = width if width is not None else max(1.5 * scale, 0.06)
    ring = amp[(np.abs(rr - r) < w) & (rr > inner_mask)]
    if ring.size < 8:
        return float("nan")
    return float(1.4826 * np.median(np.abs(ring - np.median(ring))))


def contrast_curve(res, psf, centre, flux: float, scale: float, radii, h: int, inner_mask: float = 0.0,
                   nsigma: float = DETECT_SNR) -> dict[float, float]:
    """The contrast (mag fainter than an amplitude ``flux`` star) of an ``nsigma`` point source at each radius."""
    amp = amplitude_map(res, psf)
    out = {}
    for r in radii:
        sd = ring_noise(amp, centre, scale, r, h, inner_mask=inner_mask)
        out[r] = round(-2.5 * math.log10(nsigma * sd / flux), 2) if sd > 0 and flux > 0 else None
    return out


def offset_ratio(res, psf, centre, offset, flux: float, h: int) -> float:
    """The PSF-matched amplitude at ``centre + offset`` over ``flux``: a companion's flux ratio, or what an artefact
    leaves at that offset."""
    k = shifted(psf, centre[0] + offset[0], centre[1] + offset[1], h)
    return float((np.nan_to_num(res) * k).sum() / (k ** 2).sum()) / flux


def inject_recover(res, psf, centre, flux: float, offset, dmags, h: int, noise_sd: float) -> dict[float, float]:
    """The S/N at which a point source ``dm`` mag fainter than ``flux``, added at ``centre + offset``, is measured over
    what is already there; ``noise_sd`` is the amplitude noise at that separation (``ring_noise``)."""
    base = offset_ratio(res, psf, centre, offset, flux, h) * flux
    k = shifted(psf, centre[0] + offset[0], centre[1] + offset[1], h)
    return {dm: round((offset_ratio(res + flux * 10 ** (-0.4 * dm) * k, psf, centre, offset, flux, h) * flux - base)
                      / noise_sd, 2) for dm in dmags}


def snr_map(res, psf, centre, scale: float, h: int, inner_mask: float = 0.0, step: float = 0.05) -> np.ndarray:
    """The matched-filter amplitude over its own ring scatter, ring by ring: a source stands out against what the
    PSF residual leaves at the same separation."""
    amp = amplitude_map(res, psf)
    rr = _radius(amp.shape, centre, scale, h)
    out = np.zeros_like(amp)
    for r in np.arange(max(inner_mask, step), rr.max(), step):
        ring = (np.abs(rr - r) <= step / 2) & (rr > inner_mask)
        if ring.sum() < 8:
            continue
        v = amp[ring]
        sd = 1.4826 * np.median(np.abs(v - np.median(v)))
        if sd > 0:
            out[ring] = (v - np.median(v)) / sd
    return out


def sep_pa(east: float, north: float) -> tuple[float, float]:
    """Separation (arcsec) and position angle (degrees east of north) of an (east, north) offset."""
    return math.hypot(east, north), math.degrees(math.atan2(east, north)) % 360


def predicted_offsets(gaia_en, target_pm_masyr, dt_yr: float) -> dict:
    """Where a source Gaia saw at offset ``gaia_en`` (east, north, arcsec) from the target should be ``dt_yr`` later:
    a stationary background star stays put while the target moves by its proper motion (east, north, mas/yr), so the
    offset changes by -pm dt; a bound companion moves with the target, so the offset stays (orbital motion over a
    decade at these separations is far below the astrometric error)."""
    e, n = gaia_en
    be, bn = e - target_pm_masyr[0] * dt_yr / 1000, n - target_pm_masyr[1] * dt_yr / 1000
    out = {}
    for k, (x, y) in {"background": (be, bn), "comoving": (e, n)}.items():
        s, p = sep_pa(x, y)
        out[k] = {"east": round(x, 4), "north": round(y, 4), "sep": round(s, 4), "pa": round(p, 2)}
    return out


FALSE_ALARM, MIN_COMPARISONS = 0.05, 10


def false_alarm_fraction(ratio: float, comparison) -> float:
    """The share of comparison stars whose residual at the same offset is at least ``ratio``."""
    v = np.asarray(list(comparison), float)
    return float((v >= ratio).mean()) if v.size else float("nan")


def exceeds_comparison(ratio: float, comparison, alpha: float = FALSE_ALARM, min_n: int = MIN_COMPARISONS) -> bool:
    """True when fewer than ``alpha`` of at least ``min_n`` comparison stars leave as much at that offset."""
    v = list(comparison)
    return len(v) >= min_n and false_alarm_fraction(ratio, v) < alpha


def empirical_snr(ratio: float, comparison, min_n: int = MIN_COMPARISONS) -> float:
    """How many robust (1.4826 MAD) standard deviations ``ratio`` sits above the comparison stars' residuals at the
    same offset: the significance against what the subtraction itself leaves there, correlated residuals included."""
    v = np.asarray(list(comparison), float)
    if v.size < min_n:
        return float("nan")
    med = float(np.median(v))
    sd = 1.4826 * float(np.median(np.abs(v - med)))
    return (ratio - med) / sd if sd > 0 else float("nan")


def verdict(per_image: list[dict]) -> str:
    """``confirmed``: at least DETECT_SNR and above both artefact tests in two or more independent exposures;
    ``single_exposure``: in one only; ``artefact_like``: at DETECT_SNR somewhere but never above the artefact
    tests; else ``not_detected``."""
    clean = [p for p in per_image if p["flux_snr"] >= DETECT_SNR and p["above_loo"] and p["above_saturated"]]
    if len(clean) >= 2:
        return "confirmed"
    if clean:
        return "single_exposure"
    if any(p["flux_snr"] >= DETECT_SNR for p in per_image):
        return "artefact_like"
    return "not_detected"
