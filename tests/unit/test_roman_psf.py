"""tools/roman_psf.py: the pure image analysis behind the Roman F146 context check (empirical PSF, point-source fits,
contrast curve, injection-recovery, artefact tests and the proper-motion prediction). Synthetic stars only; no file,
no network."""
import math

import numpy as np
import pytest

from tools import roman_psf as rp

H = 15


def gauss(dx=0.0, dy=0.0, sigma=1.4, h=H):
    yy, xx = np.mgrid[-h:h + 1, -h:h + 1]
    g = np.exp(-((xx - dx) ** 2 + (yy - dy) ** 2) / (2 * sigma ** 2))
    return g / g.sum()


def star_image(sources, noise=0.0, bg=0.0, seed=0, h=H):
    """sources: (flux, dx, dy) relative to the stamp centre."""
    img = sum(f * gauss(dx, dy, h=h) for f, dx, dy in sources) + bg
    rng = np.random.default_rng(seed)
    return img + (rng.normal(0, noise, img.shape) if noise else 0)


def test_build_psf_recovers_template_from_offset_stars():
    stamps = [rp.recentre(star_image([(1000, dx, dy)], bg=3.0), H)
              for dx, dy in ((0.3, -0.2), (-0.4, 0.1), (0.1, 0.45), (-0.25, -0.35), (0.0, 0.0))]
    psf = rp.build_psf(stamps, H)
    truth = gauss() / gauss()[H - 4:H + 5, H - 4:H + 5].sum()
    assert np.abs(psf - truth).max() < 0.02 * truth.max()


def test_fit_single_star_recovers_flux_and_position():
    img = star_image([(5000, 0.3, -0.2)], noise=0.5)
    psf = gauss() / gauss()[H - 4:H + 5, H - 4:H + 5].sum()
    fit = rp.fit_sources(img, np.full(img.shape, 0.5), np.ones(img.shape, bool), psf, [(4000, 0.0, 0.0)], H)
    (f, dx, dy), = fit["sources"]
    assert f * psf.sum() == pytest.approx(5000, rel=0.01)
    assert (dx, dy) == pytest.approx((0.3, -0.2), abs=0.02)


def test_fit_two_stars_recovers_faint_companion():
    """A companion 5.9 mag fainter, 9 px away: the double fit finds its contrast and offset."""
    img = star_image([(50000, 0.0, 0.0), (50000 * 10 ** (-0.4 * 5.9), -5.5, -3.8)], noise=0.3, seed=3)
    psf = gauss() / gauss()[H - 4:H + 5, H - 4:H + 5].sum()
    e, use = np.full(img.shape, 0.3), np.ones(img.shape, bool)
    fit = rp.fit_sources(img, e, use, psf, [(45000, 0, 0), (100, -5.0, -4.0)], H)
    (f0, *_), (f1, x1, y1) = fit["sources"]
    assert -2.5 * math.log10(f1 / f0) == pytest.approx(5.9, abs=0.1)
    assert (x1, y1) == pytest.approx((-5.5, -3.8), abs=0.15)
    assert fit["flux_snr"][1] > 20


def test_fit_ignores_masked_saturated_core():
    """Saturated core pixels set to zero and masked: the wings still give the flux."""
    img = star_image([(80000, 0.1, 0.1)], noise=0.3)
    use = np.ones(img.shape, bool)
    use[H - 1:H + 2, H - 1:H + 2] = False
    img[H - 1:H + 2, H - 1:H + 2] = 0.0
    psf = gauss() / gauss()[H - 4:H + 5, H - 4:H + 5].sum()
    fit = rp.fit_sources(img, np.full(img.shape, 0.3), use, psf, [(50000, 0, 0)], H)
    assert fit["sources"][0][0] * psf.sum() == pytest.approx(80000, rel=0.01)


def test_offset_ratio_measures_companion_and_is_zero_without_one():
    psf = gauss() / gauss()[H - 4:H + 5, H - 4:H + 5].sum()
    clean = np.zeros((2 * H + 1, 2 * H + 1))
    assert rp.offset_ratio(clean, psf, (0.0, 0.0), (-5.5, -3.8), 1000.0, H) == pytest.approx(0.0, abs=1e-12)
    comp = 1000.0 * 0.0045 * rp.shifted(psf, -5.5, -3.8, H)
    assert rp.offset_ratio(comp, psf, (0.0, 0.0), (-5.5, -3.8), 1000.0, H) == pytest.approx(0.0045, rel=0.02)


def test_contrast_curve_white_noise_matches_analytic_limit():
    """In white noise of sd s, a 5 sigma point source carries 5 s sqrt(N_eff) with N_eff = 1 / sum(psf_unit^2)."""
    h = 40
    psf = gauss(h=h) / gauss(h=h)[h - 4:h + 5, h - 4:h + 5].sum()
    res = np.random.default_rng(1).normal(0, 2.0, psf.shape)
    flux = 1e5
    curve = rp.contrast_curve(res, psf, (0.0, 0.0), flux, 0.1, [1.0, 2.0], h, inner_mask=0.0)
    unit = psf / psf.sum()
    expect = -2.5 * math.log10(5 * 2.0 * math.sqrt(1 / (unit ** 2).sum()) / (flux * psf.sum()))
    for r in (1.0, 2.0):
        assert curve[r] == pytest.approx(expect, abs=0.25)


def test_injection_snr_scales_by_one_mag():
    h = 30
    psf = gauss(h=h) / gauss(h=h)[h - 4:h + 5, h - 4:h + 5].sum()
    res = np.random.default_rng(2).normal(0, 1.0, psf.shape)
    snr = rp.inject_recover(res, psf, (0.0, 0.0), 2e5, (6.0, -4.0), [4.0, 5.0], h, noise_sd=1.0)
    assert snr[4.0] / snr[5.0] == pytest.approx(10 ** 0.4, rel=0.05)


def test_predicted_offset_for_the_kic_6146676_source():
    """Gaia 2017.5 offset (E, N) = (-0.708, 0.255) arcsec; target pm (-12.37, -25.17) mas/yr; 9.3 yr later a
    stationary background star sits at 0.769 arcsec, PA 309.5; a bound companion stays at 0.753, PA 289.8."""
    p = rp.predicted_offsets((-0.708, 0.255), (-12.37, -25.17), 9.3)
    assert p["background"]["sep"] == pytest.approx(0.769, abs=0.002)
    assert p["background"]["pa"] == pytest.approx(309.5, abs=0.3)
    assert p["comoving"]["sep"] == pytest.approx(0.753, abs=0.002)
    assert p["comoving"]["pa"] == pytest.approx(289.8, abs=0.3)


def test_sep_pa_convention_east_of_north():
    assert rp.sep_pa(0.0, 1.0) == pytest.approx((1.0, 0.0))
    assert rp.sep_pa(1.0, 0.0) == pytest.approx((1.0, 90.0))
    assert rp.sep_pa(-1.0, 0.0)[1] == pytest.approx(270.0)


def test_bad_dq_rejects_do_not_use_and_saturated_but_not_jumps():
    q = np.array([0, 1, 2, 4, 6, 1 << 30])
    assert rp.bad_dq(q).tolist() == [False, True, True, False, True, False]


@pytest.mark.parametrize("snr, above_loo, above_sat, n_frames, verdict", [
    ([15.5, 16.0], [True, True], [True, True], 2, "confirmed"),
    ([15.5, 3.0], [True, False], [True, True], 2, "single_exposure"),
    ([2.5, 1.6], [False, False], [True, True], 2, "not_detected"),
    ([15.5, 16.0], [True, True], [False, True], 2, "single_exposure"),
])
def test_verdict_needs_two_independent_clean_detections(snr, above_loo, above_sat, n_frames, verdict):
    per = [{"flux_snr": s, "above_loo": a, "above_saturated": b} for s, a, b in zip(snr, above_loo, above_sat)]
    assert rp.verdict(per) == verdict


def test_false_alarm_fraction_and_rule():
    """The share of comparison stars whose residual at the offset is at least the target's: below 5 % (with at
    least 10 comparisons) the target's signal is not what the artefact leaves."""
    vals = [0.0001 * i for i in range(100)]                  # 0 .. 0.0099
    assert rp.false_alarm_fraction(0.0095, vals) == pytest.approx(0.05)
    assert rp.exceeds_comparison(0.0099, vals) is True        # 1 of 100 at least as high
    assert rp.exceeds_comparison(0.0090, vals) is False       # 10 of 100
    assert rp.exceeds_comparison(0.5, vals[:9]) is False      # too few comparisons to say


def test_empirical_snr_is_robust_z_against_comparison_stars():
    rng = np.random.default_rng(5)
    comp = rng.normal(0.001, 0.0005, 400)
    assert rp.empirical_snr(0.001 + 5 * 0.0005, comp) == pytest.approx(5.0, abs=0.5)
    assert rp.empirical_snr(0.005, comp + np.r_[np.zeros(390), np.full(10, 0.3)]) == pytest.approx(8.0, abs=0.8)
    assert math.isnan(rp.empirical_snr(0.005, comp[:5]))
