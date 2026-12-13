"""Gaia DR4 context checks (spec docs/superpowers/specs/2026-12-12-gaia-dr4-context-check-design.md): an asynchronous
TAP client (the synchronous queue was saturated at the DR4 release), a SHA-256 proof manifest, and the pure analysis
functions the per-star CLI ``tools/dr4_context.py`` uses. Known DR4 issues (ESA known-issues page, read 2026-12-12)
are handled here: NSS lookups bypass the ``non_single_star`` flag, a null parallax with an NSS astrometry origin is a
binary solution, sources closer than 120 mas are duplicates, and new sources from the crowded-field or
source-environment analyses are only "possible"."""
from __future__ import annotations

import hashlib
import json
import math
import time
from pathlib import Path

from skysift.net import ServiceUnavailable, looks_like_error_document

TAP_BASE = "https://gea.esac.esa.int/tap-server/tap"
DUPLICATE_MAS = 120.0
NSS_ORIGINS = ("nss_acceleration_astro", "nss_two_body_orbit")
MAIN_ORIGINS = ("", "agis", "gaia_source", "all_source_astrometry")


# --- asynchronous TAP -------------------------------------------------------------------------------------------------

def run_async(adql: str, *, session, base: str = TAP_BASE, poll_s: float = 5.0, timeout_s: float = 1800.0,
              sleep=time.sleep, now=time.monotonic, submit_attempts: int = 5, backoff: float = 1.5, expect_column: str = "source_id") -> bytes:
    """Submit ``adql`` as an asynchronous job that runs at once (PHASE=RUN), poll its phase until COMPLETED and return
    the CSV result. Raises ServiceUnavailable on ERROR/ABORTED, on a timeout, on a submit that keeps failing, or on a
    result that is an error document."""
    data = {"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "PHASE": "RUN", "QUERY": adql}
    job, last = None, ""
    for attempt in range(submit_attempts):
        try:
            r = session.post(f"{base}/async", data=data, allow_redirects=False, timeout=120)
            if r.status_code in (200, 201, 303) and r.headers.get("Location"):
                job = r.headers["Location"]
                break
            last = f"HTTP {r.status_code}"
            if r.status_code in (400, 401, 403, 404):
                break
        except Exception as e:  # noqa: BLE001  (connection errors, timeouts)
            last = repr(e)
        if attempt < submit_attempts - 1:
            sleep(backoff * (2 ** attempt))
    if job is None:
        raise ServiceUnavailable(f"gaia async submit failed: {last}")
    start = now()
    while True:
        try:  # a dropped connection while polling is transient: keep polling until the timeout
            phase = session.get(f"{job}/phase", timeout=60).content.decode(errors="replace").strip().upper()
        except Exception as e:  # noqa: BLE001
            phase = f"UNREACHABLE ({e!r})"
        if phase == "COMPLETED":
            break
        if phase in ("ERROR", "ABORTED"):
            raise ServiceUnavailable(f"gaia async job {job} ended in {phase}")
        if now() - start >= timeout_s:
            raise ServiceUnavailable(f"gaia async job {job} timeout after {timeout_s:.0f} s (phase {phase})")
        sleep(poll_s)
    result = None
    for attempt in range(submit_attempts):
        try:
            r = session.get(f"{job}/results/result", timeout=600)
            if getattr(r, "status_code", 200) != 200:
                raise ServiceUnavailable(f"HTTP {r.status_code}")
            result = r.content
            break
        except Exception as e:  # noqa: BLE001
            last = repr(e)
            if attempt < submit_attempts - 1:
                sleep(backoff * (2 ** attempt))
    if result is None:
        raise ServiceUnavailable(f"gaia async job {job} result could not be fetched: {last}")
    err = looks_like_error_document(result)
    header = result.split(b"\n", 1)[0].decode(errors="replace").strip().lower().split(",")
    if err or expect_column not in header:
        raise ServiceUnavailable(f"gaia async job {job} returned no CSV with a {expect_column} header: "
                                 f"{err or result[:120]!r}")
    return result


def save_proof(name: str, adql: str, data: bytes, err: str | None, proof_dir: Path) -> dict:
    """Write ``<name>.csv`` and record it in ``manifest.json`` (adql, file, bytes, error, sha256); return the entry."""
    proof_dir = Path(proof_dir)
    proof_dir.mkdir(parents=True, exist_ok=True)
    out = proof_dir / f"{name}.csv"
    out.write_bytes(data)
    entry = {"adql": adql, "file": out.name, "bytes": len(data), "error": err,
             "sha256": hashlib.sha256(data).hexdigest()}
    man_path = proof_dir / "manifest.json"
    manifest = json.loads(man_path.read_text(encoding="utf-8")) if man_path.exists() else {}
    manifest[name] = entry
    man_path.write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
    return entry


# --- analysis ---------------------------------------------------------------------------------------------------------

DR4_MINUS_DR3_YR = 1.5          # DR4 reference epoch 2017.5, DR3 2016.0 (DR4 data model, dr3_neighbourhood recipe)
POSSIBLE_ORIGINS = ("gaia_source_environment", "crowded_field_source")
DR3_PLX_LIMIT_MAS, DR3_PM_LIMIT_MASYR = 0.3, 3.0     # the DR3 study's co-moving limits (b_neighbours.py)


def _f(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def sep_arcsec(ra1, dec1, ra2, dec2) -> float:
    """Great-circle separation in arcsec (haversine), inputs in degrees."""
    p1, p2 = math.radians(dec1), math.radians(dec2)
    dp, dl = p2 - p1, math.radians(ra2 - ra1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return math.degrees(2 * math.asin(min(1.0, math.sqrt(h)))) * 3600


def _pos(r: dict, back_to_dr3: bool = False) -> tuple[float, float]:
    ra, dec = float(r["ra"]), float(r["dec"])
    if back_to_dr3:
        pmra, pmdec = _f(r.get("pmra")) or 0.0, _f(r.get("pmdec")) or 0.0
        ra -= pmra * DR4_MINUS_DR3_YR / 3.6e6 / math.cos(math.radians(dec))
        dec -= pmdec * DR4_MINUS_DR3_YR / 3.6e6
    return ra, dec


def required_depth(depth_ppm: float, dg: float) -> float:
    """The eclipse depth (fraction) a fully blended neighbour dG = G_nb - G_target mag away needs to make the observed
    dip, with the exact dilution: depth x (F_target + F_nb) / F_nb = depth x (1 + 10^(0.4 dG)). Above 1.0 it cannot."""
    return depth_ppm * 1e-6 * (1 + 10 ** (0.4 * dg))


def collapse_duplicates(rows: list[dict], mas: float = DUPLICATE_MAS) -> list[dict]:
    """One row per group of sources closer than ``mas``: the brightest is kept, with the others' ids in
    ``duplicates`` (DR4 known issue: 118,920 such pairs remain in gaia_source)."""
    kept: list[dict] = []
    for r in sorted(rows, key=lambda r: _f(r.get("phot_g_mean_mag")) or 99.0):
        ra, dec = _pos(r)
        for k in kept:
            if sep_arcsec(ra, dec, *_pos(k)) * 1000 < mas:
                k["duplicates"].append(r["source_id"])
                break
        else:
            kept.append({**r, "duplicates": []})
    return kept


def _probable(xm_rows: list[dict]) -> list[dict]:
    """probable_match pairs, one per DR3 id: when several DR4 sources claim one DR3 source (a split), only the
    closest (smallest angular_distance, then smallest |magnitude_difference|) is kept, so the others stay free."""
    best: dict[str, dict] = {}
    key = lambda x: (_f(x.get("angular_distance")) if _f(x.get("angular_distance")) is not None else 1e99,  # noqa: E731
                     abs(_f(x.get("magnitude_difference")) or 0.0))
    for x in xm_rows:
        if str(x.get("probable_match", "")).strip().lower() not in ("true", "1", "t"):
            continue
        d3 = str(x.get("dr3_source_id"))
        if d3 not in best or key(x) < key(best[d3]):
            best[d3] = x
    return list(best.values())


def crossmatch_claims(xm_rows: list[dict], dr3_id: str) -> list[str]:
    """Every DR4 source with probable_match to ``dr3_id``, closest first (more than one means DR4 split it)."""
    rows = [x for x in xm_rows if str(x.get("dr3_source_id")) == str(dr3_id)
            and str(x.get("probable_match", "")).strip().lower() in ("true", "1", "t")]
    return [x["source_id"] for x in sorted(rows, key=lambda x: _f(x.get("angular_distance")) or 0.0)]


def find_candidate(dr4_rows, dr3_id: str, xmatch_rows, ra, dec, radius_arcsec: float = 0.5):
    """The candidate's DR4 row: by the DR3 crossmatch (probable_match), else the nearest DR4 source within
    ``radius_arcsec`` of the dossier position. Returns (row, "crossmatch" | "position") or (None, "none")."""
    ids = {x["source_id"] for x in _probable(xmatch_rows) if str(x.get("dr3_source_id")) == str(dr3_id)}
    for r in dr4_rows:
        if r["source_id"] in ids:
            return r, "crossmatch"
    near = sorted((sep_arcsec(ra, dec, *_pos(r, back_to_dr3=True)), i) for i, r in enumerate(dr4_rows))
    if near and near[0][0] <= radius_arcsec:
        return dr4_rows[near[0][1]], "position"
    return None, "none"


def new_in_dr4(dr4_rows, dr3_rows, xmatch_rows, radius_arcsec: float = 1.0) -> list[dict]:
    """DR4 sources with no DR3 counterpart. Matching is one-to-one: crossmatch pairs (probable_match) first, then
    each remaining DR3 source takes its nearest remaining DR4 source within ``radius_arcsec`` (DR4 moved back to epoch
    2016.0), so a DR3 source that DR4 splits in two leaves one of them new. Each new source carries ``origin_flag``:
    "possible" when its astrometry comes from the source-environment or crowded-field analysis (spurious sources are
    known there), else "main"."""
    pairs = [(x["source_id"], str(x.get("dr3_source_id"))) for x in _probable(xmatch_rows)]
    taken4 = {a for a, _ in pairs}
    taken3 = {b for _, b in pairs}
    free4 = [r for r in dr4_rows if r["source_id"] not in taken4
             and not any(d in taken4 for d in r.get("duplicates", []))]
    cands = sorted((sep_arcsec(*_pos(r, back_to_dr3=True), *_pos(d)), r["source_id"], str(d["source_id"]))
                   for r in free4 for d in dr3_rows if str(d["source_id"]) not in taken3)
    for sep, a, b in cands:
        if sep > radius_arcsec:
            break
        if a not in taken4 and b not in taken3:
            taken4.add(a)
            taken3.add(b)
    out = []
    for r in dr4_rows:
        if r["source_id"] in taken4 or any(d in taken4 for d in r.get("duplicates", [])):
            continue
        origin = (r.get("astrometry_origin") or "").strip()
        out.append({**r, "origin_flag": "possible" if origin in POSSIBLE_ORIGINS else "main"})
    return out


def astrometry(row: dict, nss_rows: dict[str, list[dict]], failed=()) -> dict:
    """The candidate's DR4 astrometry with the binary solutions found by direct NSS lookup (not the flag). A null
    parallax with an NSS astrometry origin is recovered from that table (DR4 known issue: ~3 million such sources)."""
    sid = str(row["source_id"])
    binaries = sorted(t for t, rows in nss_rows.items() if any(str(r.get("source_id")) == sid for r in rows))
    origin = (row.get("astrometry_origin") or "").strip()
    plx, pmra, pmdec, src = _f(row.get("parallax")), _f(row.get("pmra")), _f(row.get("pmdec")), "gaia_source"
    if plx is None and origin in nss_rows:
        for r in nss_rows[origin]:
            if str(r.get("source_id")) == sid and _f(r.get("parallax")) is not None:
                plx, pmra, pmdec, src = _f(r["parallax"]), _f(r.get("pmra")), _f(r.get("pmdec")), origin
                break
    return {"source_id": sid, "astrometry_origin": origin, "parallax": plx, "parallax_error": _f(row.get("parallax_error")),
            "pmra": pmra, "pmdec": pmdec, "ruwe": _f(row.get("ruwe")), "parallax_source": src,
            "binary_solutions": binaries, "binary_by_null_parallax": origin in NSS_ORIGINS,
            "nss_incomplete": sorted(failed)}


def _comoving(n: dict, c: dict, sep: float) -> tuple[bool | None, bool | None]:
    """(DR3 study's fixed limits, the El-Badry, Rix & Heintz 2021 wide-binary test). The second needs parallaxes
    consistent within 3 sigma and dmu <= 0.44 (plx/mas)^1.5 (sep/arcsec)^-0.5 + 2 sigma_dmu (orbital motion allowed);
    it is None when any error is missing (a missing error is not zero) or the candidate parallax is not positive."""
    vals = [_f(n.get(k)) for k in ("parallax", "pmra", "pmdec")] + [_f(c.get(k)) for k in ("parallax", "pmra", "pmdec")]
    if any(v is None for v in vals):
        return None, None
    p, a, d, pc, ac, dc = vals
    da, dd = a - ac, d - dc
    dpm = math.hypot(da, dd)
    fixed = abs(p - pc) < DR3_PLX_LIMIT_MAS and dpm < DR3_PM_LIMIT_MASYR
    errs = [_f(r.get(k + "_error")) for r in (n, c) for k in ("parallax", "pmra", "pmdec")]
    if any(e is None or e <= 0 for e in errs) or pc <= 0 or sep <= 0:
        return fixed, None
    ep, ea, ed, epc, eac, edc = errs
    s_plx = math.hypot(ep, epc)
    s_a, s_d = math.hypot(ea, eac), math.hypot(ed, edc)
    s_dpm = math.hypot(da * s_a, dd * s_d) / dpm if dpm > 0 else math.hypot(s_a, s_d) / math.sqrt(2)
    mu_orbit = 0.44 * pc ** 1.5 / math.sqrt(sep)
    return fixed, abs(p - pc) < 3 * s_plx and dpm <= mu_orbit + 2 * s_dpm


def neighbour_table(dr4_rows, cand: dict, depths_ppm: list[float]) -> list[dict]:
    """Every DR4 source but the candidate, by separation: required eclipse depth and whether it can mimic each signal
    by magnitude, and two co-moving tests: ``comoving`` (El-Badry, Rix & Heintz 2021, the verdict) and
    ``comoving_dr3_limits`` (the DR3 study's fixed limits, kept only to compare like for like)."""
    g0 = float(cand["phot_g_mean_mag"])
    ra0, dec0 = _pos(cand)
    out = []
    for r in dr4_rows:
        if r["source_id"] == cand["source_id"] or cand["source_id"] in r.get("duplicates", []):
            continue
        sep = sep_arcsec(ra0, dec0, *_pos(r))
        gm = _f(r.get("phot_g_mean_mag"))
        dg = None if gm is None else gm - g0
        req = [None if dg is None else required_depth(d, dg) for d in depths_ppm]
        fixed, comoving = _comoving(r, cand, sep)
        out.append({"source_id": r["source_id"], "sep_arcsec": round(sep, 3), "sep_kepler_px": round(sep / 3.98, 2),
                    "G": gm, "dG": None if dg is None else round(dg, 3), "bp_rp": _f(r.get("bp_rp")),
                    "parallax": _f(r.get("parallax")), "ruwe": _f(r.get("ruwe")),
                    "astrometry_origin": (r.get("astrometry_origin") or "").strip(), "required_depth": req,
                    "can_mimic": [None if x is None else x <= 1.0 for x in req],
                    "comoving": comoving, "comoving_dr3_limits": fixed})
    return sorted(out, key=lambda n: n["sep_arcsec"])


# --- the DR4 all-source tables: sources that gaia_source leaves out ---------------------------------------------------
# Bit meanings: DR4 data model 25.2.1 (all_source_astrometry), read 2026-12-13.
QUALITY_BITS = ("position_error_gt_100mas", "older_agis_or_idu_astrometry", "lt_5_fov_transits",
                "lost_duplicate_pairing", "spurious_candidate")
SPURIOUS_BITS = ("attitude_gaps", "processing_issues", "no_agis_solution", "single_observation",
                 "bright_source_spike", "sso_transits_only")


def decode_bits(value, names: tuple[str, ...]) -> list[str]:
    """The names of the bits set in an integer flag (bit 0 first); an empty or missing flag sets none."""
    v = _f(value)
    return [] if v is None else [n for i, n in enumerate(names) if int(v) >> i & 1]


def _status(quality: list[str], spurious: list[str]) -> str:
    """One status per source, by precedence: a lost duplicate pairing means another source already carries this
    one's light; then ESA's spurious-candidate bit or any spurious_class reason; else the source is unflagged."""
    if "lost_duplicate_pairing" in quality:
        return "duplicate"
    if "spurious_candidate" in quality or spurious:
        return "flagged_spurious"
    return "unflagged"


def all_source_only(ast_rows, phot_rows, cand: dict, depths_ppm: list[float]) -> list[dict]:
    """Every all_source_astrometry row in the cone with in_gaia_source false (so absent from the gaia_source
    neighbour table), by separation from the candidate, with its decoded flags, status, G from
    all_source_photometry (phot_g_mean_mag, else raw_g_mean_mag) and the required eclipse depth per signal."""
    phot = {str(p["source_id"]): p for p in phot_rows}
    g0 = float(cand["phot_g_mean_mag"])
    ra0, dec0 = _pos(cand)
    out = []
    for r in ast_rows:
        sid = str(r["source_id"])
        if str(r.get("in_gaia_source", "")).strip().lower() != "false" or sid == str(cand["source_id"]):
            continue
        p = phot.get(sid, {})
        gm, gcol = _f(p.get("phot_g_mean_mag")), "phot_g_mean_mag"
        if gm is None:
            gm, gcol = _f(p.get("raw_g_mean_mag")), "raw_g_mean_mag"
        if gm is None:
            gcol = None
        dg = None if gm is None else gm - g0
        req = [None if dg is None else required_depth(d, dg) for d in depths_ppm]
        q, s = decode_bits(r.get("quality_flag"), QUALITY_BITS), decode_bits(r.get("spurious_class"), SPURIOUS_BITS)
        sep = sep_arcsec(ra0, dec0, float(r["ra"]), float(r["dec"]))
        out.append({"source_id": sid, "sep_arcsec": round(sep, 3), "sep_kepler_px": round(sep / 3.98, 2),
                    "G": gm, "g_column": gcol, "dG": None if dg is None else round(dg, 3),
                    "required_depth": req, "can_mimic": [None if x is None else x <= 1.0 for x in req],
                    "status": _status(q, s), "quality_flag": r.get("quality_flag"), "quality_bits": q,
                    "spurious_class": r.get("spurious_class"), "spurious_bits": s,
                    "astrometric_params": r.get("astrometric_params"), "matched_transits": r.get("matched_transits"),
                    "visibility_periods_used": r.get("visibility_periods_used")})
    return sorted(out, key=lambda n: n["sep_arcsec"])


def all_source_summary(rows: list[dict]) -> dict:
    """Counts by status; the unflagged sources are the ones a blend analysis has to address."""
    unf = [r for r in rows if r["status"] == "unflagged"]
    return {"total": len(rows), **{k: sum(r["status"] == k for r in rows)
                                   for k in ("flagged_spurious", "duplicate", "unflagged")},
            "unflagged_can_mimic": sum(any(m for m in r["can_mimic"] if m) for r in unf),
            "unflagged_within_2arcsec": sum(r["sep_arcsec"] <= 2.0 for r in unf)}
