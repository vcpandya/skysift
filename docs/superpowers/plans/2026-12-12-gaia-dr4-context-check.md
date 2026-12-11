# Gaia DR4 Context Check Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run Gaia DR4 neighbour, companion and new-source checks for KIC 6146676 and KIC 6699887 and write them up as study reports, without touching the engine.

**Architecture:** Pure logic and an asynchronous TAP client live in `tools/gaia_dr4.py` (tested like `tools/extinction.py`). A thin CLI `tools/dr4_context.py --star <id>` runs the queries for one star, saves every raw response in `docs/candidates/<star>/context-dr4/archive-proof/` with a SHA-256 manifest, and writes `results.json`. Reports are written by hand from `results.json`, as the DR3 `context/REPORT.md` files were.

**Tech Stack:** Python 3, `requests`, `skysift.net.ServiceUnavailable`, pytest, Gaia archive TAP (`https://gea.esac.esa.int/tap-server/tap`), ADQL on `gaiadr4.*` and `gaiadr3.*`.

**Spec:** `docs/superpowers/specs/2026-12-12-gaia-dr4-context-check-design.md`

## Global Constraints

- No change to `src/skysift/`, dossier versions, fingerprints, `docs/dossiers/` or Zenodo records.
- Cone radius 30 arcsec; Kepler pixel 3.98 arcsec.
- Duplicates: DR4 pairs closer than 120 mas are one source.
- Required eclipse depth = depth_ppm * 1e-6 * 10^(0.4 * dG); a source can mimic only if dG > 0 and the result < 1.
- Do not trust `gaia_source.non_single_star`; query `gaiadr4.nss_*` directly by source_id.
- A null DR4 parallax with `astrometry_origin` in (`nss_acceleration_astro`, `nss_two_body_orbit`) is a binary solution: recover parallax and proper motion from that table.
- New sources whose DR4 origin is the crowded-field or source-environment analysis are labelled "possible", never "blend".
- All Gaia queries go through the asynchronous TAP endpoint (`/tap/async`); the synchronous queue returns HTTP 503 at release time.
- Commits: only after Vikram has approved committing in this session.

Stars:

| id | RA | Dec | Gaia DR3 | depth_ppm (signals) | notes |
|---|---|---|---|---|---|
| kic-006146676 | 297.868708651717 | 41.45556694086529 | 2073896294004902272 | 2165 | KIC-only source KIC 6146680 at 3.99 arcsec (position from the DR3 `context/archive-proof` KIC VizieR response) |
| kic-006699887 | 294.14563 | 42.187986 | 2077554781499350144 | 1159.86 (15.114 d), 993.06 (47.691 d) | |

## Review Focus

1. The candidate itself has no DR4 counterpart by crossmatch (renamed or split): the script must fall back to a position match within 0.5 arcsec and say so, not crash. Test in Task 2.
2. The candidate's DR4 parallax is null because it has an NSS solution: report it as a binary signal, not as missing data. Test in Task 2.
3. A "new" DR4 source sits within 120 mas of another DR4 source: it is a duplicate, not new. Test in Task 2.
4. The async job ends in ERROR or never finishes: the proof entry records the error and the script continues with the other queries. Test in Task 1.
5. A query returns an HTML or VOTable error document with HTTP 200: treated as an error, not as an empty CSV (reuse `skysift.net.looks_like_error_document`). Test in Task 1.

---

### Task 1: Async TAP client and proof manifest

**Files:**
- Create: `tools/gaia_dr4.py`
- Test: `tests/unit/test_gaia_dr4.py`

**Interfaces:**
- Produces: `run_async(adql: str, *, session, base: str = TAP_BASE, poll_s: float = 5.0, timeout_s: float = 1800.0, sleep=time.sleep) -> bytes` (raises `ServiceUnavailable` on ERROR, ABORTED, timeout, or an error document); `save_proof(name: str, adql: str, data: bytes, err: str | None, proof_dir: Path) -> dict` (writes `<name>.csv`, updates `manifest.json` with `{"adql", "file", "bytes", "error", "sha256"}`, returns the entry); `TAP_BASE = "https://gea.esac.esa.int/tap-server/tap"`.

- [ ] **Step 1: Write the failing tests** with a fake session: `test_run_async_returns_result_after_executing` (POST to `{base}/async` with `REQUEST=doQuery, LANG=ADQL, FORMAT=csv, PHASE=RUN` answered with a 303 Location; phase polls return `EXECUTING` then `COMPLETED`; result GET returns `b"source_id\n1\n"`; assert the bytes); `test_run_async_raises_on_error_phase`; `test_run_async_raises_on_timeout` (fake `sleep` advances a clock past `timeout_s`); `test_run_async_retries_503_on_submit` (first POST 503, second 303); `test_error_document_is_an_error` (result body `<html>…SERVICE ERROR…`); `test_save_proof_writes_sha256` (assert `sha256` equals `hashlib.sha256(data).hexdigest()` and the manifest round-trips).
- [ ] **Step 2: Run** `python -m pytest tests/unit/test_gaia_dr4.py -p no:cacheprovider -q`. Expected: FAIL, module missing.
- [ ] **Step 3: Implement** `run_async` and `save_proof` in `tools/gaia_dr4.py`. Submit retries up to 5 times with backoff 1.5 on 503; poll `{job}/phase`; fetch `{job}/results/result`.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** `tools/gaia_dr4.py tests/unit/test_gaia_dr4.py` as `feat(tools): async Gaia TAP client with proof manifest for the DR4 checks`.

### Task 2: Analysis functions

**Files:**
- Modify: `tools/gaia_dr4.py`
- Test: `tests/unit/test_gaia_dr4.py`

**Interfaces:**
- Consumes: CSV rows as `list[dict[str, str]]` (from `csv.DictReader`).
- Produces:
  - `required_depth(depth_ppm: float, dg: float) -> float | None` (None when dg <= 0)
  - `collapse_duplicates(rows: list[dict], mas: float = 120.0) -> list[dict]` (keeps the brighter of each pair, adds `duplicate_of`)
  - `find_candidate(dr4_rows, dr3_id: str, xmatch_rows, ra, dec, radius_arcsec: float = 0.5) -> tuple[dict | None, str]` (returns the row and `"crossmatch"`, `"position"` or `"none"`)
  - `new_in_dr4(dr4_rows, dr3_rows, xmatch_rows, radius_arcsec: float = 1.0) -> list[dict]` (DR4 sources with no DR3 match by crossmatch or by position, each with `origin_flag` of `"main"` or `"possible"`)
  - `astrometry(row: dict, nss_rows: dict[str, list[dict]]) -> dict` (parallax, pm, ruwe, `binary_solution: str | None`, `parallax_source: "gaia_source" | "<nss table>"`)
  - `neighbour_table(dr4_rows, cand: dict, depths_ppm: list[float]) -> list[dict]` (sep arcsec and px, G, dG, required depth per signal, `can_mimic` per signal, co-moving test as in `docs/candidates/kic-006146676/context/b_neighbours.py`)

- [ ] **Step 1: Write the failing tests:** `test_required_depth_2165ppm_dg2` (== 2165e-6 * 10**0.8 within 1e-9); `test_required_depth_brighter_is_none`; `test_duplicates_within_120mas_collapse` (two rows 0.1 arcsec apart give one row with `duplicate_of`); `test_duplicates_at_130mas_stay`; `test_find_candidate_falls_back_to_position` (no xmatch row, a DR4 row 0.2 arcsec away gives `"position"`); `test_find_candidate_none`; `test_new_in_dr4_ignores_crossmatched_and_near_dr3` ; `test_new_in_dr4_flags_environment_origin_possible`; `test_null_parallax_nss_is_binary` (row with empty parallax and `astrometry_origin="nss_two_body_orbit"` plus an NSS row gives `binary_solution` set and the NSS parallax); `test_neighbour_table_two_signals` (one neighbour, depths [1159.86, 993.06] give two required depths).
- [ ] **Step 2: Run the tests.** Expected: FAIL.
- [ ] **Step 3: Implement** the functions. Separations by the haversine formula in arcsec; the DR4 origin column name comes from the DR4 data model chapter 25.1 (check it there; if the column differs, rename in code and test together).
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit** as `feat(tools): DR4 neighbour, duplicate, new-source and NSS analysis`.

### Task 3: Per-star query CLI

**Files:**
- Create: `tools/dr4_context.py`
- Test: `tests/unit/test_gaia_dr4.py` (CLI with a fake `run_async`)

**Interfaces:**
- Consumes: everything from Tasks 1 and 2.
- Produces: `python tools/dr4_context.py --star kic-006146676|kic-006699887 [--only <query names>]`, writing `docs/candidates/<star>/context-dr4/archive-proof/*.csv`, `manifest.json` and `results.json` with keys `candidate`, `candidate_match`, `astrometry`, `nss`, `neighbours`, `new_in_dr4`, `kic_only_check` (6146676 only), `errors`.

- [ ] **Step 1: Read the DR4 data model** (`https://gea.esac.esa.int/archive/documentation/GDR4/Gaia_archive/chap_datamodel/`, sections 25.1, 25.7, 25.10) and write the exact table and column names into a `QUERIES` dict at the top of `tools/dr4_context.py`: `dr4_cone` (gaiadr4.gaia_source in the 30 arcsec cone with ra, dec, G, BP-RP, parallax, pm, ruwe, astrometry_origin), `dr3_cone` (gaiadr3.gaia_source, same cone), `xmatch` (the DR4 to DR3 crossmatch table for the cone's DR4 ids), `nss_<table>` (each `gaiadr4.nss_*` table for the candidate's DR4 id), `dr4_candidate` (`SELECT *` for the candidate).
- [ ] **Step 2: Write the failing test** `test_cli_writes_results_with_fake_archive`: monkeypatch `run_async` to serve fixture CSVs from `tmp_path`, run `main(["--star", "kic-006699887", "--out", str(tmp_path)])`, assert `results.json` has all keys, two required depths per neighbour, and a manifest entry per query; `test_cli_continues_after_one_query_fails` (one fake raises `ServiceUnavailable`; `errors` names it, the rest are present).
- [ ] **Step 3: Implement** `main(argv: list[str] | None = None) -> int` with the star table from Global Constraints. A failed query is saved with its error and later steps that need it record `"skipped: <query> failed"`.
- [ ] **Step 4: Run** `python -m pytest tests/unit/test_gaia_dr4.py -p no:cacheprovider -q`. Expected: PASS. Then the full suite `python -m pytest -p no:cacheprovider -q`. Expected: no new failures.
- [ ] **Step 5: Commit** as `feat(tools): dr4_context CLI for the per-star Gaia DR4 checks`.

### Task 4: Run, report and compare

**Files:**
- Create: `docs/candidates/kic-006146676/context-dr4/{REPORT.md,results.json,archive-proof/}`
- Create: `docs/candidates/kic-006699887/context-dr4/{REPORT.md,results.json,archive-proof/}`
- Create: `docs/candidates/dr4-vs-dr3.md`

- [ ] **Step 1: Run** `python tools/dr4_context.py --star kic-006146676` and `--star kic-006699887`. Expected: `results.json` with empty `errors`. If the archive still rejects jobs, stop here, report the error text to Vikram, and leave the outputs uncommitted.
- [ ] **Step 2: Write each REPORT.md** in the DR3 report's shape: a summary table (candidate match, RUWE DR3 vs DR4, NSS result, neighbours that can mimic per signal, new DR4 sources with required depths), then one section per check, a "What this does not exclude" list, the known-issue caveats that applied, and the manifest table (name, bytes, SHA-256). Every number from `results.json`. For KIC 6146676 state whether a DR4 source lies within 2 arcsec of KIC 6146680.
- [ ] **Step 3: Write `docs/candidates/dr4-vs-dr3.md`**: one table per star, rows = check, columns = DR3, DR4, changed?; a closing paragraph on whether any DR4 result changes a verdict in the dossiers.
- [ ] **Step 4: Verify** that every number in the three Markdown files appears in a `results.json` (spot-check at least the RUWE values, the new-source count and each required depth).
- [ ] **Step 5: Commit** as `docs(candidates): Gaia DR4 context checks for KIC 6146676 and KIC 6699887`.
