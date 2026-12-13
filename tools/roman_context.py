"""Roman WFI F146 context check for one star: are the close Gaia DR4 all-source detections real?

    .venv-roman/Scripts/python.exe tools/roman_context.py --star kic-006146676 | kic-006699887 [--out DIR]

Runs under its own interpreter, like tools/triceratops_check.py, because the Roman file readers are not engine
dependencies. Make it once, from the repository root:

    uv venv .venv-roman --python 3.12
    uv pip install -p .venv-roman/Scripts/python.exe numpy scipy pandas pyarrow requests asdf roman_datamodels matplotlib

What it does. Asks MAST (CAOM cone, 7.2 arcsec) for the public Roman images over the star, downloads every level-2
calibrated exposure that covers it and the deepest level-3 coadd with its source catalogue into ``data/roman/`` (the
image files are hundreds of MB, so only their SHA-256, size and MAST URI are kept in ``archive-proof/manifest.json``;
the catalogue and MAST's answers are committed). In each image it builds an empirical PSF from isolated, unflagged
field stars of the coadd catalogue, fits the target with pixels flagged DO_NOT_USE or SATURATED left out, and for each
DR4 all-source detection within 1.2 arcsec (``../context-dr4/results.json``) measures (i) the forced amplitude at the
position a stationary background star would have at the image epoch, (ii) a free two-source fit started there, (iii)
what the same subtraction leaves at that offset around every reference star (leave-one-out PSF) and, when the target
is saturated, around saturated field stars of similar flux, and (iv) the injection S/N at that offset. A 5 sigma
contrast curve comes from the ring scatter of the matched-filter residual. The verdict per source
(``tools.roman_psf.verdict``) counts only the level-2 exposures, which are independent; the coadd is built from them.
The analysis itself is in ``tools/roman_psf.py`` and tested there.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
import urllib.parse
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import roman_psf as rp

MAST = "https://mast.stsci.edu/api/v0/invoke"
DOWNLOAD = "https://mast.stsci.edu/api/v0.1/Download/file"
CACHE = ROOT / "data" / "roman"
CONE_DEG = 0.002
STAMP_ARCSEC, FIT_ARCSEC, CLOSE_ARCSEC = 1.65, 1.4, 1.2
DR4_EPOCH = 2017.5
RADII = [0.2, 0.3, 0.4, 0.5, 0.6, 0.75, 0.9, 1.1]
INJECT_DMAG = [4.0, 5.0, 6.0, 7.0, 8.0]
REF_CUTS = {"abmag": (13.5, 17.5), "r50": (0.14, 0.22), "isolation_arcsec": 3.0, "away_from_target_arcsec": 3.0}
SATURATED_FLUX = (0.25, 4.0)                    # comparison saturated stars: total flux within this factor of target


def mast(req: dict, session) -> dict:
    r = session.post(MAST, data="request=" + urllib.parse.quote(json.dumps(req)),
                     headers={"Content-type": "application/x-www-form-urlencoded"}, timeout=300)
    r.raise_for_status()
    return r.json()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(product: dict, session) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / product["productFilename"]
    if not path.exists():
        tmp = path.with_suffix(path.suffix + ".part")
        with session.get(DOWNLOAD, params={"uri": product["dataURI"]}, stream=True, timeout=900) as r:
            r.raise_for_status()
            with open(tmp, "wb") as o:
                o.writelines(r.iter_content(1 << 20))
        tmp.replace(path)
    return path


def decimal_year(iso: str) -> float:
    t = datetime.fromisoformat(str(iso))
    start = datetime(t.year, 1, 1)
    return t.year + (t - start).total_seconds() / (datetime(t.year + 1, 1, 1) - start).total_seconds()


def star_inputs(star: str) -> dict:
    """The target (DR4 position, proper motion, G) and its all-source detections within CLOSE_ARCSEC, from the DR4
    context check's outputs."""
    d = ROOT / "docs" / "candidates" / star / "context-dr4"
    res = json.loads((d / "results.json").read_text(encoding="utf-8"))
    c = res["candidate"]
    with open(d / "archive-proof" / "all_source_cone.csv", encoding="utf-8") as f:
        pos = {r["source_id"]: r for r in csv.DictReader(f)}
    ra0, dec0 = float(c["ra"]), float(c["dec"])
    close = []
    for n in res["all_source_only"]:
        if n["sep_arcsec"] > CLOSE_ARCSEC:
            continue
        p = pos[n["source_id"]]
        east = (float(p["ra"]) - ra0) * math.cos(math.radians(dec0)) * 3600
        north = (float(p["dec"]) - dec0) * 3600
        close.append({"source_id": n["source_id"], "G": n["G"], "status_dr4": n["status"], "gaia_offset": [east, north],
                      "gaia_sep_pa": [round(v, 3) for v in rp.sep_pa(east, north)]})
    return {"ra": ra0, "dec": dec0, "pm": [float(c["pmra"]), float(c["pmdec"])], "G": float(c["phot_g_mean_mag"]),
            "dr4_source_id": c["source_id"], "close": close, "depths_ppm": res["depths_ppm"]}


def sky_at(ra, dec, east_as, north_as):
    return ra + east_as / 3600 / math.cos(math.radians(dec)), dec + north_as / 3600


def analyse_image(path: Path, kind: str, s: dict, cat, rdm) -> dict:
    m = rdm.open(path)
    img = np.asarray(m.data, float)
    err = np.asarray(m.err, float)
    if kind == "cal":
        bad = rp.bad_dq(np.asarray(m.dq))
        epoch = decimal_year(m.meta.exposure.start_time)
        saturated = (np.asarray(m.dq).astype(np.int64) & rp.SATURATED) != 0
        label = f"{m.meta.instrument.detector} {path.name.split('_')[0]}_{path.name.split('_')[1]}"
    else:
        bad = ~np.isfinite(img) | (np.asarray(m.weight) <= 0)
        epoch = decimal_year(m.meta.coadd_info.time_mean)
        saturated = None
        label = "coadd " + path.name.split("_f146")[0]
    w = m.meta.wcs
    dt = epoch - DR4_EPOCH
    ra1, dec1 = sky_at(s["ra"], s["dec"], s["pm"][0] * dt / 1000, s["pm"][1] * dt / 1000)
    tx, ty = (float(v) for v in w.invert(ra1, dec1))
    r2, d2 = w(tx + 1, ty)
    scale = float(math.hypot((r2 - ra1) * math.cos(math.radians(dec1)), d2 - dec1) * 3600)
    h = round(STAMP_ARCSEC / scale)
    ny, nx = img.shape
    if not (h + 2 < tx < nx - h - 3 and h + 2 < ty < ny - h - 3):
        return {"image": label, "skipped": "target too close to the image edge"}

    def stamp(a, x, y):
        xi, yi = round(x), round(y)
        return a[yi - h:yi + h + 1, xi - h:xi + h + 1], xi, yi

    # reference stars from the coadd catalogue
    lo, hi = REF_CUTS["abmag"]
    c = cat[cat.kron_abmag.between(lo, hi) & (cat.image_flags == 0) & cat.fluxfrac_radius_50.between(*REF_CUTS["r50"])
            & (cat.nn_distance > REF_CUTS["isolation_arcsec"])]
    refs = []
    for _, r in c.iterrows():
        x, y = (float(v) for v in w.invert(r.ra, r.dec))
        if not (np.isfinite(x) and h + 2 < x < nx - h - 3 and h + 2 < y < ny - h - 3):
            continue
        if math.hypot(x - tx, y - ty) * scale < REF_CUTS["away_from_target_arcsec"]:
            continue
        st, xi, yi = stamp(img, x, y)
        b, _, _ = stamp(bad, x, y)
        if not np.isfinite(st).all() or b[h - 2:h + 3, h - 2:h + 3].any() or st[h, h] <= 0:
            continue
        refs.append({"label": int(r.label), "stamp": rp.recentre(st, h), "raw": st, "err": stamp(err, x, y)[0],
                     "bad": b, "x": x - xi, "y": y - yi})
    psf = rp.build_psf([r["stamp"] for r in refs], h)

    st, xi, yi = stamp(img, tx, ty)
    e, _, _ = stamp(err, tx, ty)
    b, _, _ = stamp(bad, tx, ty)
    yy, xx = np.mgrid[-h:h + 1, -h:h + 1]
    x0, y0 = tx - xi, ty - yi
    rr = np.hypot(xx - x0, yy - y0) * scale
    target_saturated = bool(b[rr < 0.2].any()) if kind == "cal" else None
    core = 0.12 if (kind != "cal" and s.get("saturated_in_cal")) else 0.0
    use = ~b & (rr < FIT_ARCSEC) & (rr > core) & np.isfinite(st)
    single = rp.fit_sources(st, e, use, psf, [(float(np.nansum(st[h - 4:h + 5, h - 4:h + 5])), x0, y0)], h)
    (a, fx, fy), = single["sources"]
    res = single["residual"]
    amp = rp.amplitude_map(res, psf)
    inner = max(core, 0.1)
    out = {"image": label, "kind": kind, "file": path.name, "epoch": round(epoch, 4), "pixel_scale_arcsec": round(scale, 4),
           "n_reference_stars": len(refs), "target_saturated": target_saturated, "core_mask_arcsec": core,
           "target_amplitude": round(a, 2), "target_offset_from_prediction_arcsec": round(math.hypot(fx - x0, fy - y0) * scale, 3),
           "single_fit_chi2_red": round(single["chi2_red"], 2),
           "contrast_5sigma_mag": {str(k): v for k, v in rp.contrast_curve(res, psf, (fx, fy), a, scale, RADII, h, inner_mask=inner).items()},
           "sources": []}

    def to_pix(east, north):
        rx, dx_ = sky_at(ra1, dec1, east, north)
        px, py = (float(v) for v in w.invert(rx, dx_))
        return px - tx, py - ty                  # pixel offset from the predicted target position

    def to_sky(dxp, dyp):
        R0, D0 = w(xi + fx, yi + fy)
        R1, D1 = w(xi + fx + dxp, yi + fy + dyp)
        return (R1 - R0) * math.cos(math.radians(D0)) * 3600, (D1 - D0) * 3600

    # comparison sets for the artefact tests, measured once per offset
    def loo_ratios(off):
        vals = []
        for i, r in enumerate(refs):
            p_i = rp.build_psf([q["stamp"] for j, q in enumerate(refs) if j != i], h)
            f_i = rp.fit_sources(r["raw"], r["err"], ~r["bad"] & np.isfinite(r["raw"]) & (np.hypot(xx - r["x"], yy - r["y"]) * scale < FIT_ARCSEC),
                                 p_i, [(float(np.nansum(r["raw"][h - 4:h + 5, h - 4:h + 5])), r["x"], r["y"])], h)
            ai, xi_, yi_ = f_i["sources"][0]
            vals.append(rp.offset_ratio(f_i["residual"], p_i, (xi_, yi_), off, ai, h))
        return vals

    sat_stamps = []
    if saturated is not None and target_saturated:
        from scipy.ndimage import center_of_mass
        from scipy.ndimage import label as lab_
        lab, n = lab_(saturated)
        sizes = np.bincount(lab.ravel())
        tflux = float(np.nansum(np.where(b, 0, st)[h - 9:h + 10, h - 9:h + 10]))
        for k, (cy, cx) in enumerate(center_of_mass(np.ones_like(lab), lab, range(1, n + 1)), start=1):
            if not (9 <= sizes[k] <= 20) or not (h + 2 < cx < nx - h - 3 and h + 2 < cy < ny - h - 3):
                continue
            if math.hypot(cx - tx, cy - ty) * scale < 2.0:
                continue
            s2, sxi, syi = stamp(img, cx, cy)
            b2, _, _ = stamp(bad, cx, cy)
            if np.isnan(s2).mean() > 0.05 or b2.sum() > 20:
                continue
            if not (SATURATED_FLUX[0] * tflux < float(np.nansum(np.where(b2, 0, s2)[h - 9:h + 10, h - 9:h + 10])) < SATURATED_FLUX[1] * tflux):
                continue
            sat_stamps.append((s2, stamp(err, cx, cy)[0], b2, cx - sxi, cy - syi))

    def sat_ratios(off):
        vals = []
        for s2, e2, b2, sx, sy in sat_stamps:
            r2_ = np.hypot(xx - sx, yy - sy) * scale
            f2 = rp.fit_sources(s2, e2, ~b2 & np.isfinite(s2) & (r2_ < FIT_ARCSEC) & (r2_ > 0.15), psf,
                                [(float(np.nansum(np.where(b2, 0, s2))) * 2, sx, sy)], h)
            a2, x2, y2 = f2["sources"][0]
            if math.hypot(x2 - sx, y2 - sy) > 1.0 or not (SATURATED_FLUX[0] * a < a2 < SATURATED_FLUX[1] * a):
                continue                         # a failed comparison fit (a cosmic ray, a blend), not a star like the target
            ox, oy = x2 + off[0], y2 + off[1]
            if b2[round(h + oy) - 1:round(h + oy) + 2, round(h + ox) - 1:round(h + ox) + 2].any():
                continue
            vals.append(rp.offset_ratio(f2["residual"], psf, (x2, y2), off, a2, h))
        return vals

    marks = []                                   # (pixel offset from the fitted target, detected?) for the figure
    for src in s["close"]:
        pred = rp.predicted_offsets(src["gaia_offset"], s["pm"], dt)
        bx, by = to_pix(pred["background"]["east"], pred["background"]["north"])
        off = (bx - (fx - x0), by - (fy - y0))   # offset from the fitted target
        sep_pred = pred["background"]["sep"]
        noise = rp.ring_noise(amp, (fx, fy), scale, sep_pred, h, inner_mask=inner)
        forced = rp.offset_ratio(res, psf, (fx, fy), off, a, h) * a
        cx0, cy0 = to_pix(pred["comoving"]["east"], pred["comoving"]["north"])
        off_co = (cx0 - (fx - x0), cy0 - (fy - y0))
        forced_co = rp.offset_ratio(res, psf, (fx, fy), off_co, a, h) * a
        double = rp.fit_sources(st, e, use, psf, [(a, fx, fy), (max(forced, 0.002 * a), fx + off[0], fy + off[1])], h)
        (a0, gx, gy), (a1, cx_, cy_) = double["sources"]
        moved = math.hypot(cx_ - (fx + off[0]), cy_ - (fy + off[1])) * scale
        free_ok = a1 > 0 and moved < 0.25
        meas_off = (cx_ - gx, cy_ - gy) if free_ok else off
        east, north = to_sky(*meas_off)
        ratio = (a1 / a0) if free_ok else forced / a
        loo = loo_ratios(meas_off)
        sat = sat_ratios(meas_off) if sat_stamps else []
        snr = double["flux_snr"][1] if free_ok else forced / noise
        entry = {"source_id": src["source_id"], "predicted_background": pred["background"], "predicted_comoving": pred["comoving"],
                 "forced_snr": round(forced / noise, 2), "forced_snr_comoving": round(forced_co / noise, 2),
                 "injection_snr_comoving": {str(k): v for k, v in rp.inject_recover(res, psf, (fx, fy), a, off_co, INJECT_DMAG, h, noise).items()}, "free_fit_converged_near_prediction": free_ok,
                 "flux_snr": round(float(snr), 2), "flux_ratio": round(float(ratio), 5),
                 "dmag": round(-2.5 * math.log10(ratio), 2) if ratio > 0 else None,
                 "measured": {"east": round(east, 4), "north": round(north, 4),
                              **dict(zip(("sep", "pa"), (round(v, 3) for v in rp.sep_pa(east, north))))},
                 "dchi2_two_vs_one": round(single["chi2"] - double["chi2"], 1),
                 "loo": {"n": len(loo), "max": round(max(loo), 5) if loo else None},
                 "saturated_stars": {"n": len(sat), "p95": round(float(np.percentile(sat, 95)), 5) if sat else None,
                                     "median": round(float(np.median(sat)), 5) if sat else None},
                 "injection_snr": {str(k): v for k, v in rp.inject_recover(res, psf, (fx, fy), a, off, INJECT_DMAG, h, noise).items()}}
        entry["above_loo"] = bool(loo) and ratio > max(loo)
        entry["saturated_stars"]["false_alarm_fraction"] = round(rp.false_alarm_fraction(ratio, sat), 4) if sat else None
        entry["above_saturated"] = (not target_saturated) or rp.exceeds_comparison(ratio, sat)
        # significance against the empirical null at this offset: saturated comparisons when the target is
        # saturated, else the leave-one-out reference stars; the verdict takes the smaller of this and the fit's
        null = sat if target_saturated else loo
        entry["empirical_snr"] = round(rp.empirical_snr(ratio, null), 2)
        emp = entry["empirical_snr"]
        entry["snr_for_verdict"] = round(float(snr) if math.isnan(emp) else min(float(snr), emp), 2)
        if free_ok:
            dbg = pred["background"]
            entry["distance_to_background_prediction_arcsec"] = round(math.hypot(east - dbg["east"], north - dbg["north"]), 3)
            dco = pred["comoving"]
            entry["distance_to_comoving_prediction_arcsec"] = round(math.hypot(east - dco["east"], north - dco["north"]), 3)
        out["sources"].append(entry)
        marks.append((meas_off, entry["flux_snr"] >= rp.DETECT_SNR and entry["above_loo"]))
    out["_arrays"] = {"residual": res, "snr": rp.snr_map(res, psf, (fx, fy), scale, h, inner_mask=inner),
                      "centre": (fx, fy), "scale": scale, "h": h,
                      "marks": marks}
    return out


def figure(images: list[dict], star: str, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    shown = [i for i in images if "_arrays" in i]
    fig, axes = plt.subplots(2, len(shown), figsize=(3.6 * len(shown), 7.2), squeeze=False)
    for col, im in enumerate(shown):
        A = im["_arrays"]
        h, s, (cx, cy) = A["h"], A["scale"], A["centre"]
        ext = [(-h - .5 - cx) * s, (h + .5 - cx) * s, (-h - .5 - cy) * s, (h + .5 - cy) * s]
        yy, xx = np.mgrid[-h:h + 1, -h:h + 1]
        outer = A["residual"][np.hypot(xx - cx, yy - cy) * s > 0.3]
        sd = max(1.4826 * float(np.median(np.abs(outer - np.median(outer)))), 1e-9)   # the scatter away from the core
        axes[0, col].imshow(A["residual"] / sd, origin="lower", cmap="RdBu_r", vmin=-6, vmax=6, extent=ext)
        k = axes[1, col].imshow(A["snr"], origin="lower", cmap="magma", vmin=-3, vmax=8, extent=ext)
        axes[0, col].set_title(im["image"], fontsize=8)
        for (ox, oy), found in A["marks"]:
            for ax in axes[:, col]:
                ax.add_patch(plt.Circle((ox * s, oy * s), 0.17, fill=False, lw=1.2, ls="-" if found else ":",
                                        color="lime" if found else "cyan"))
        axes[1, col].set_xlabel("detector x offset (arcsec)", fontsize=8)
    axes[0, 0].set_ylabel("PSF-subtracted residual", fontsize=8)
    axes[1, 0].set_ylabel("ring-normalised S/N", fontsize=8)
    fig.colorbar(k, ax=axes[1, :].tolist(), shrink=0.8, label="S/N")
    fig.suptitle(f"{star}: Roman WFI F146, target PSF subtracted (detector frame)", fontsize=10)
    fig.savefig(path, dpi=110, bbox_inches="tight")
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    import pandas as pd
    import requests
    import roman_datamodels as rdm
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--star", required=True, choices=["kic-006146676", "kic-006699887"])
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    out = a.out or ROOT / "docs" / "candidates" / a.star / "context-roman"
    proof = out / "archive-proof"
    proof.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    s = star_inputs(a.star)
    manifest = {}

    def keep(name: str, data: bytes) -> None:
        (proof / name).write_bytes(data)
        manifest[name] = {"file": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}

    cone = mast({"service": "Mast.Caom.Cone", "params": {"ra": s["ra"], "dec": s["dec"], "radius": CONE_DEG},
                 "format": "json", "pagesize": 2000}, session)
    obs = [d for d in cone["data"] if str(d.get("obs_collection", "")).upper() == "ROMAN"]
    keep("mast_cone_roman.json", json.dumps(obs, indent=1, sort_keys=True).encode())
    prods = mast({"service": "Mast.Caom.Products", "params": {"obsid": ",".join(str(d["obsid"]) for d in obs)},
                  "format": "json", "pagesize": 5000}, session)["data"]
    keep("mast_products.json", json.dumps(prods, indent=1, sort_keys=True).encode())
    l3 = sorted((d for d in obs if int(d.get("calib_level") or 0) == 3), key=lambda d: -float(d.get("t_exptime") or 0))
    if not l3:
        print("no level-3 Roman coadd over this star", file=sys.stderr)
        return 1
    deep = l3[0]["obs_id"]
    by_name = {p["productFilename"]: p for p in prods}
    cal = sorted(n for n in by_name if n.endswith("_cal.asdf"))
    coadd = f"{deep}_coadd.asdf"
    catname = f"{deep}_cat.parquet"
    files = {}
    for n in cal + [coadd, catname]:
        p = by_name[n]
        path = fetch(p, session)
        files[n] = path
        manifest[n] = {"file": n, "uri": p["dataURI"], "bytes": path.stat().st_size, "mast_size": int(p["size"]),
                       "sha256": sha256(path), "cached_at": str(path.relative_to(ROOT)).replace("\\", "/")}
        print("have", n, path.stat().st_size)
    keep(catname, files[catname].read_bytes())
    cat = pd.read_parquet(files[catname])

    images = [analyse_image(files[n], "cal", s, cat, rdm) for n in cal]
    s["saturated_in_cal"] = any(i.get("target_saturated") for i in images)
    images.append(analyse_image(files[coadd], "coadd", s, cat, rdm))
    figure(images, a.star, out / "residuals.png")

    verdicts = {}
    for src in s["close"]:
        per = [{**x, "flux_snr": x["snr_for_verdict"]} for i in images if i.get("kind") == "cal"
               for x in i["sources"] if x["source_id"] == src["source_id"]]
        verdicts[src["source_id"]] = {"verdict": rp.verdict(per), "snr_for_verdict": [p["flux_snr"] for p in per], "n_exposures": len(per), "G": src["G"],
                                      "status_dr4": src["status_dr4"], "gaia_sep_pa_2017.5": src["gaia_sep_pa"]}
    res = {"star": a.star, "target": {k: s[k] for k in ("dr4_source_id", "ra", "dec", "pm", "G")},
           "dr4_epoch": DR4_EPOCH, "reference_star_cuts": REF_CUTS, "detect_snr": rp.DETECT_SNR,
           "verdicts": verdicts, "images": [{k: v for k, v in i.items() if k != "_arrays"} for i in images]}
    (out / "results.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    (proof / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
    print(json.dumps(verdicts, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
