"""Gaia DR4 context checks for one star (plan docs/superpowers/plans/2026-12-12-gaia-dr4-context-check.md).

    python tools/dr4_context.py --star kic-006146676 | kic-006699887 [--out DIR]

Runs every query as an asynchronous TAP job, saves each raw response with its SHA-256 in
``<out>/archive-proof/`` and writes ``<out>/results.json``. A failed query is recorded in ``errors`` and the checks
that need it are skipped; the others still run. Table and column names: DR4 data model chapter 25 (read 2026-12-12).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from skysift.net import ServiceUnavailable  # noqa: E402
from tools import gaia_dr4 as g  # noqa: E402
from tools.gaia_dr4 import run_async  # noqa: E402,F401  (patched in tests)

STARS = {
    "kic-006146676": {"ra": 297.868708651717, "dec": 41.45556694086529, "dr3": "2073896294004902272",
                      "depths_ppm": [2165.0], "signals": ["40.291 d"],
                      "kic_only": {"kic": 6146680, "ra": 297.869570, "dec": 41.456467, "Kp": 18.852,
                                   "source": "C_vizier_KIC.tsv in ../context/archive-proof"}},
    "kic-006699887": {"ra": 294.14563, "dec": 42.187986, "dr3": "2077554781499350144",
                      "depths_ppm": [1159.8592, 993.06264], "signals": ["15.114 d", "47.691 d"]},
}
RADIUS_DEG = 30 / 3600
NSS_TABLES = ("nss_acceleration_astro", "nss_two_body_orbit", "nss_vim_fl", "nss_multiple_orbits",
              "nss_non_linear_spectro", "nss_resolved_pair", "optical_pair")
DR4_COLS = ("source_id, ra, dec, ra_error, dec_error, parallax, parallax_error, pmra, pmra_error, pmdec, pmdec_error, "
            "ruwe, astrometric_excess_noise, ipd_frac_multi_peak, phot_g_mean_mag, bp_rp, phot_variable_flag, "
            "astrometry_origin")
AS_COLS = ("source_id, ra, dec, in_gaia_source, quality_flag, spurious_class, unreliable_astrometry, astro_pipeline, "
           "astrometric_params, matched_transits, visibility_periods_used, duplicated_source, "
           "astrometric_duplicate_source_id")
DR3_COLS = ("source_id, ra, dec, parallax, parallax_error, pmra, pmra_error, pmdec, pmdec_error, ruwe, "
            "phot_g_mean_mag, bp_rp, non_single_star")


def _cone(ra, dec, alias=""):
    p = f"{alias}." if alias else ""
    return f"1=CONTAINS(POINT({p}ra,{p}dec),CIRCLE({ra},{dec},{RADIUS_DEG:.8f}))"


def _rows(data: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(data.decode("utf-8", errors="replace")))) if data else []


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--star", required=True, choices=sorted(STARS))
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    star = STARS[a.star]
    out = a.out or ROOT / "docs" / "candidates" / a.star / "context-dr4"
    proof = out / "archive-proof"
    session = requests.Session()
    errors: dict[str, str] = {}

    def query(name: str, adql: str) -> list[dict] | None:
        try:
            data, err = run_async(adql, session=session), None
        except ServiceUnavailable as e:
            data, err = b"", str(e)
            errors[name] = err
        g.save_proof(name, adql, data, err, proof)
        print(name, len(data), err or "")
        return None if err else _rows(data)

    ra, dec = star["ra"], star["dec"]
    dr4 = query("dr4_cone", f"SELECT {DR4_COLS} FROM gaiadr4.gaia_source WHERE {_cone(ra, dec)}")
    dr3 = query("dr3_cone", f"SELECT {DR3_COLS} FROM gaiadr3.gaia_source WHERE {_cone(ra, dec)}")
    xm = None
    if dr4:  # by the cone's ids: a JOIN against the whole of gaia_source was ABORTED by the archive on 2026-12-12
        ids = ",".join(r["source_id"] for r in dr4)
        xm = query("xmatch", "SELECT source_id, dr3_source_id, angular_distance, magnitude_difference, "
                             "proper_motion_propagation, probable_match FROM gaiadr4.dr3_neighbourhood "
                             f"WHERE source_id IN ({ids})")

    res: dict = {"star": a.star, "signals": star["signals"], "depths_ppm": star["depths_ppm"], "candidate": None,
                 "candidate_match": "skipped: dr4_cone failed", "astrometry": None, "nss": {}, "neighbours": [],
                 "new_in_dr4": [], "all_source_only": "skipped: no candidate", "all_source_summary": None,
                 "errors": errors}
    cand = None
    if dr4 is not None:
        cand, res["candidate_match"] = g.find_candidate(dr4, star["dr3"], xm or [], ra, dec)
    if cand is not None:
        sid = cand["source_id"]
        full = query("dr4_candidate", f"SELECT * FROM gaiadr4.gaia_source WHERE source_id={sid}")
        res["candidate"] = (full or [cand])[0]
        nss = {}
        for t in NSS_TABLES:
            rows = query(t, f"SELECT * FROM gaiadr4.{t} WHERE source_id={sid}")
            if rows is not None:
                nss[t] = rows
        res["nss"] = {t: len(r) for t, r in nss.items()}
        res["astrometry"] = g.astrometry(res["candidate"], nss, failed=[t for t in NSS_TABLES if t in errors])
        res["candidate_dr3_claims"] = g.crossmatch_claims(xm or [], star["dr3"])
        dedup = g.collapse_duplicates(dr4)
        res["duplicates_collapsed"] = {r["source_id"]: r["duplicates"] for r in dedup if r["duplicates"]}
        res["neighbours"] = g.neighbour_table(dedup, cand, star["depths_ppm"])
        if dr3 is not None:
            depth_by = {n["source_id"]: n for n in res["neighbours"]}
            res["new_in_dr4"] = [{"source_id": r["source_id"], "origin_flag": r["origin_flag"],
                                  **{k: depth_by[r["source_id"]][k] for k in ("sep_arcsec", "G", "dG",
                                                                               "required_depth", "can_mimic")}}
                                 for r in g.new_in_dr4(dedup, dr3, xm or []) if r["source_id"] in depth_by]
        else:
            res["new_in_dr4"] = "skipped: dr3_cone failed"
        # Sources outside gaia_source (DR4 all-source tables): flagged, never silently dropped.
        ast = query("all_source_cone", f"SELECT {AS_COLS} FROM gaiadr4.all_source_astrometry WHERE {_cone(ra, dec)}")
        if ast is None:
            res["all_source_only"] = "skipped: all_source_cone failed"
        else:
            extra = [r["source_id"] for r in ast if str(r.get("in_gaia_source", "")).strip().lower() == "false"]
            phot = query("all_source_phot", "SELECT source_id, phot_g_mean_mag, raw_g_mean_mag, unreliable_g, bp_rp "
                                            f"FROM gaiadr4.all_source_photometry WHERE source_id IN ({','.join(extra)})"
                         ) if extra else []
            res["all_source_only"] = g.all_source_only(ast, phot or [], cand, star["depths_ppm"])
            res["all_source_summary"] = g.all_source_summary(res["all_source_only"])
            if phot is None:
                res["all_source_summary"]["photometry"] = "skipped: all_source_phot failed"
    if "kic_only" in star:
        k = star["kic_only"]
        near = [] if dr4 is None else sorted(
            ({"source_id": r["source_id"], "sep_arcsec": round(g.sep_arcsec(k["ra"], k["dec"], *g._pos(r)), 3),
              "G": g._f(r.get("phot_g_mean_mag")), "astrometry_origin": r.get("astrometry_origin")}
             for r in dr4), key=lambda r: r["sep_arcsec"])
        res["kic_only_check"] = {**k, "dr4_within_2arcsec": [n for n in near if n["sep_arcsec"] <= 2.0],
                                 "nearest_dr4": near[:1]}
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
