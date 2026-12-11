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
              sleep=time.sleep, now=time.monotonic, submit_attempts: int = 5, backoff: float = 1.5) -> bytes:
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
        phase = session.get(f"{job}/phase", timeout=60).content.decode(errors="replace").strip().upper()
        if phase == "COMPLETED":
            break
        if phase in ("ERROR", "ABORTED"):
            raise ServiceUnavailable(f"gaia async job {job} ended in {phase}")
        if now() - start >= timeout_s:
            raise ServiceUnavailable(f"gaia async job {job} timeout after {timeout_s:.0f} s (phase {phase})")
        sleep(poll_s)
    result = session.get(f"{job}/results/result", timeout=600).content
    err = looks_like_error_document(result)
    if err:
        raise ServiceUnavailable(f"gaia async job {job} returned an error document: {err}")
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
