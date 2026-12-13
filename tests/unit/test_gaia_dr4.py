"""tools/gaia_dr4.py and tools/dr4_context.py (plan 2026-12-12-gaia-dr4-context-check): the asynchronous Gaia TAP
client, the proof manifest, the DR4 analysis functions and the per-star CLI. No test reaches the network."""
import hashlib
import json

import pytest

from skysift.net import ServiceUnavailable
from tools import gaia_dr4 as g

BASE = "https://example.test/tap"
JOB = BASE + "/async/123"


class Resp:
    def __init__(self, status, content=b"", headers=None):
        self.status_code, self.content, self.headers = status, content, headers or {}
        self.text = content.decode(errors="replace")


class FakeSession:
    """Answers POST /async with the queued ``posts`` and GETs by URL suffix from ``gets`` (lists are consumed)."""

    def __init__(self, posts, phases, result=b"source_id\n1\n"):
        self.posts, self.phases, self.result = list(posts), list(phases), result
        self.post_calls = []

    def post(self, url, data=None, allow_redirects=True, timeout=None):
        self.post_calls.append((url, data))
        return self.posts.pop(0)

    def get(self, url, timeout=None):
        if url.endswith("/phase"):
            return Resp(200, self.phases.pop(0) if len(self.phases) > 1 else self.phases[0])
        if url.endswith("/results/result"):
            return Resp(200, self.result)
        raise AssertionError(url)


def _clock():
    t = {"now": 0.0}
    return (lambda: t["now"]), (lambda s: t.__setitem__("now", t["now"] + s))


def test_run_async_returns_result_after_executing():
    s = FakeSession([Resp(303, headers={"Location": JOB})], [b"EXECUTING", b"COMPLETED"])
    now, sleep = _clock()
    assert g.run_async("SELECT 1", session=s, base=BASE, sleep=sleep, now=now) == b"source_id\n1\n"
    url, data = s.post_calls[0]
    assert url == BASE + "/async"
    assert data == {"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "PHASE": "RUN", "QUERY": "SELECT 1"}


def test_run_async_raises_on_error_phase():
    s = FakeSession([Resp(303, headers={"Location": JOB})], [b"ERROR"])
    now, sleep = _clock()
    with pytest.raises(ServiceUnavailable, match="ERROR"):
        g.run_async("SELECT 1", session=s, base=BASE, sleep=sleep, now=now)


def test_run_async_raises_on_timeout():
    s = FakeSession([Resp(303, headers={"Location": JOB})], [b"EXECUTING"])
    now, sleep = _clock()
    with pytest.raises(ServiceUnavailable, match="timeout"):
        g.run_async("SELECT 1", session=s, base=BASE, sleep=sleep, now=now, timeout_s=60, poll_s=5)


def test_run_async_retries_503_on_submit():
    s = FakeSession([Resp(503), Resp(303, headers={"Location": JOB})], [b"COMPLETED"])
    now, sleep = _clock()
    assert g.run_async("SELECT 1", session=s, base=BASE, sleep=sleep, now=now) == b"source_id\n1\n"
    assert len(s.post_calls) == 2


def test_error_document_is_an_error():
    body = b"<html><head><title>503 SERVICE ERROR</title></head></html>"
    s = FakeSession([Resp(303, headers={"Location": JOB})], [b"COMPLETED"], result=body)
    now, sleep = _clock()
    with pytest.raises(ServiceUnavailable):
        g.run_async("SELECT 1", session=s, base=BASE, sleep=sleep, now=now)


def test_save_proof_writes_sha256(tmp_path):
    data = b"source_id\n42\n"
    entry = g.save_proof("q1", "SELECT 42", data, None, tmp_path)
    assert entry["sha256"] == hashlib.sha256(data).hexdigest()
    assert (tmp_path / "q1.csv").read_bytes() == data
    man = json.loads((tmp_path / "manifest.json").read_text())
    assert man["q1"] == entry and entry["adql"] == "SELECT 42" and entry["bytes"] == len(data)
    g.save_proof("q2", "SELECT 2", b"", "boom", tmp_path)
    man = json.loads((tmp_path / "manifest.json").read_text())
    assert set(man) == {"q1", "q2"} and man["q2"]["error"] == "boom"


# --- Task 2: analysis -------------------------------------------------------------------------------------------------

RA0, DEC0 = 294.14563, 42.187986
AS = 1 / 3600


def row(sid, dra_as=0.0, ddec_as=0.0, g=16.0, **kw):
    r = {"source_id": str(sid), "ra": str(RA0 + dra_as * AS / 0.7411), "dec": str(DEC0 + ddec_as * AS),
         "phot_g_mean_mag": str(g), "parallax": "1.0", "parallax_error": "0.05", "pmra": "-5.0", "pmra_error": "0.05",
         "pmdec": "-7.0", "pmdec_error": "0.05", "ruwe": "1.0", "astrometry_origin": "all_source_astrometry",
         "bp_rp": "1.5"}
    r.update({k: str(v) for k, v in kw.items()})
    return r


def test_required_depth_2165ppm_dg2():
    """Full-blend dilution: the neighbour's own eclipse is depth x (1 + 10^(0.4 dG))."""
    assert g.required_depth(2165, 2.0) == pytest.approx(2165e-6 * (1 + 10 ** 0.8), abs=1e-9)


def test_required_depth_equal_and_brighter_neighbours():
    assert g.required_depth(2165, 0.0) == pytest.approx(2 * 2165e-6, abs=1e-12)
    assert g.required_depth(2165, -0.5) == pytest.approx(2165e-6 * (1 + 10 ** -0.2), abs=1e-12)


def test_duplicates_within_120mas_collapse():
    out = g.collapse_duplicates([row(1, g=16.0), row(2, dra_as=0.1, g=17.0)])
    assert [r["source_id"] for r in out] == ["1"] and out[0]["duplicates"] == ["2"]


def test_duplicates_at_130mas_stay():
    out = g.collapse_duplicates([row(1), row(2, dra_as=0.13)])
    assert sorted(r["source_id"] for r in out) == ["1", "2"]


def test_find_candidate_by_crossmatch():
    dr4 = [row(10), row(11, dra_as=5)]
    xm = [{"source_id": "10", "dr3_source_id": "99", "probable_match": "true"}]
    cand, how = g.find_candidate(dr4, "99", xm, RA0, DEC0)
    assert cand["source_id"] == "10" and how == "crossmatch"


def test_find_candidate_falls_back_to_position():
    cand, how = g.find_candidate([row(10, dra_as=0.2), row(11, dra_as=5)], "99", [], RA0, DEC0)
    assert cand["source_id"] == "10" and how == "position"


def test_find_candidate_none():
    assert g.find_candidate([row(11, dra_as=5)], "99", [], RA0, DEC0) == (None, "none")


def test_new_in_dr4_ignores_crossmatched_and_near_dr3():
    dr4 = [row(1), row(2, dra_as=8), row(3, dra_as=-12, g=19.5)]
    dr3 = [row(1), row(55, dra_as=8.3)]
    xm = [{"source_id": "1", "dr3_source_id": "1", "probable_match": "true"}]
    new = g.new_in_dr4(dr4, dr3, xm)
    assert [r["source_id"] for r in new] == ["3"] and new[0]["origin_flag"] == "main"


def test_new_in_dr4_flags_environment_origin_possible():
    new = g.new_in_dr4([row(7, dra_as=4, astrometry_origin="gaia_source_environment")], [], [])
    assert new[0]["origin_flag"] == "possible"


def test_null_parallax_nss_is_binary():
    r = row(5, parallax="", pmra="", pmdec="", astrometry_origin="nss_two_body_orbit")
    nss = {"nss_two_body_orbit": [{"source_id": "5", "parallax": "2.5", "pmra": "1.0", "pmdec": "2.0",
                                   "solution_type": "OrbitalPoorlyConstrained"}], "nss_vim_fl": []}
    a = g.astrometry(r, nss)
    assert a["binary_solutions"] == ["nss_two_body_orbit"] and a["parallax"] == 2.5
    assert a["parallax_source"] == "nss_two_body_orbit"


def test_astrometry_single_star():
    a = g.astrometry(row(5, ruwe="0.95"), {"nss_two_body_orbit": []})
    assert a["binary_solutions"] == [] and a["parallax"] == 1.0 and a["ruwe"] == 0.95
    assert a["parallax_source"] == "gaia_source"


def test_neighbour_table_two_signals():
    cand = row(1, g=16.2)
    out = g.neighbour_table([cand, row(2, dra_as=9.7, g=18.2, parallax="0.3", pmra="2", pmdec="1")], cand,
                            [1159.86, 993.06])
    assert len(out) == 1
    n = out[0]
    assert n["required_depth"] == [pytest.approx(1159.86e-6 * (1 + 10 ** 0.8), abs=1e-9),
                                   pytest.approx(993.06e-6 * (1 + 10 ** 0.8), abs=1e-9)]
    assert n["can_mimic"] == [True, True]
    assert n["sep_arcsec"] == pytest.approx(9.7, abs=0.05)
    assert n["comoving_dr3_limits"] is False and n["comoving"] is False


def test_neighbour_table_comoving():
    cand = row(1)
    n = g.neighbour_table([cand, row(2, dra_as=6, g=18)], cand, [2165])[0]
    assert n["comoving_dr3_limits"] is True and n["comoving"] is True


def test_comoving_allows_orbital_motion():
    """El-Badry, Rix & Heintz (2021): dmu <= 0.44 (plx)^1.5 (sep)^-0.5 + 2 sigma_dmu. At 6 arcsec and 1 mas this is
    0.180 + 0.141 = 0.321 mas/yr, so a 0.15 mas/yr difference is still co-moving."""
    cand = row(1)
    n = g.neighbour_table([cand, row(2, dra_as=6, g=18, pmra=-5.15)], cand, [2165])[0]
    assert n["comoving"] is True


def test_comoving_rejects_what_dr3_limits_accept():
    """0.5 mas/yr apart passes the DR3 fixed 3 mas/yr limit, but not the error- and orbit-scaled DR4 test."""
    cand = row(1)
    n = g.neighbour_table([cand, row(2, dra_as=6, g=18, pmra=-5.5)], cand, [2165])[0]
    assert n["comoving_dr3_limits"] is True and n["comoving"] is False


def test_comoving_parallax_beyond_3_sigma():
    cand = row(1)
    n = g.neighbour_table([cand, row(2, dra_as=6, g=18, parallax=1.25)], cand, [2165])[0]
    assert n["comoving_dr3_limits"] is True and n["comoving"] is False


def test_comoving_missing_errors_is_not_assessed():
    """M5: a missing error is not zero; the error-scaled test is None, not a verdict."""
    cand = row(1)
    nb = row(2, dra_as=6, g=18)
    del nb["parallax_error"]
    n = g.neighbour_table([cand, nb], cand, [2165])[0]
    assert n["comoving"] is None


# --- Task 3: CLI ------------------------------------------------------------------------------------------------------

import csv
import io

from tools import dr4_context as dc

COLS = ["source_id", "ra", "dec", "phot_g_mean_mag", "parallax", "parallax_error", "pmra", "pmra_error", "pmdec",
        "pmdec_error", "ruwe", "astrometry_origin", "bp_rp"]


def _csv(rows, cols=COLS):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue().encode()


def fake_archive(fail=()):
    cand = row(777, g=16.22)
    dr4 = [cand, row(778, dra_as=9.7, g=18.0), row(779, dra_as=-6, g=19.6)]
    dr3 = [row(2077554781499350144, g=16.22), row(5778, dra_as=9.7, g=18.0)]
    xm = [{"source_id": "777", "dr3_source_id": "2077554781499350144", "probable_match": "true"},
          {"source_id": "778", "dr3_source_id": "5778", "probable_match": "true"}]
    xcols = ["source_id", "dr3_source_id", "probable_match"]

    def run(adql, **kw):
        for key in fail:
            if key in adql:
                raise ServiceUnavailable(f"fake failure for {key}")
        if "gaiadr4.dr3_neighbourhood" in adql:
            return _csv(xm, xcols)
        if "FROM gaiadr3.gaia_source" in adql:
            return _csv(dr3)
        if "gaiadr4.nss_" in adql or "gaiadr4.optical_pair" in adql or "gaiadr4.all_source_" in adql:
            return b"source_id\n"
        if "source_id=777" in adql.replace(" ", ""):
            return _csv([cand])
        if "FROM gaiadr4.gaia_source" in adql:
            return _csv(dr4)
        raise AssertionError(adql)
    return run


def test_cli_writes_results_with_fake_archive(tmp_path, monkeypatch):
    monkeypatch.setattr(dc, "run_async", fake_archive())
    assert dc.main(["--star", "kic-006699887", "--out", str(tmp_path)]) == 0
    res = json.loads((tmp_path / "results.json").read_text())
    for k in ("candidate", "candidate_match", "astrometry", "nss", "neighbours", "new_in_dr4", "errors"):
        assert k in res
    assert res["candidate_match"] == "crossmatch" and res["errors"] == {}
    assert all(len(n["required_depth"]) == 2 for n in res["neighbours"])
    assert [n["source_id"] for n in res["new_in_dr4"]] == ["779"]
    man = json.loads((tmp_path / "archive-proof" / "manifest.json").read_text())
    assert {"dr4_cone", "dr3_cone", "xmatch", "dr4_candidate"} <= set(man)
    assert any(k.startswith("nss_") for k in man)


def test_cli_continues_after_one_query_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(dc, "run_async", fake_archive(fail=("gaiadr4.nss_two_body_orbit",)))
    assert dc.main(["--star", "kic-006699887", "--out", str(tmp_path)]) == 0
    res = json.loads((tmp_path / "results.json").read_text())
    assert "nss_two_body_orbit" in res["errors"] and res["neighbours"]


def test_cli_kic_only_check_for_6146676(tmp_path, monkeypatch):
    monkeypatch.setattr(dc, "run_async", fake_archive())
    dc.main(["--star", "kic-006146676", "--out", str(tmp_path)])
    res = json.loads((tmp_path / "results.json").read_text())
    assert res["kic_only_check"]["kic"] == 6146680 and "dr4_within_2arcsec" in res["kic_only_check"]


class FlakyPollSession(FakeSession):
    """The first phase poll drops the connection (seen live on 2026-12-12), the next ones answer."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.dropped = False

    def get(self, url, timeout=None):
        if url.endswith("/phase") and not self.dropped:
            self.dropped = True
            raise ConnectionError("Remote end closed connection without response")
        return super().get(url, timeout)


def test_run_async_survives_a_dropped_poll():
    s = FlakyPollSession([Resp(303, headers={"Location": JOB})], [b"COMPLETED"])
    now, sleep = _clock()
    assert g.run_async("SELECT 1", session=s, base=BASE, sleep=sleep, now=now) == b"source_id\n1\n"


def test_run_async_wraps_a_persistent_connection_error():
    class Dead(FakeSession):
        def get(self, url, timeout=None):
            raise ConnectionError("down")
    now, sleep = _clock()
    with pytest.raises(ServiceUnavailable, match="timeout"):
        g.run_async("SELECT 1", session=Dead([Resp(303, headers={"Location": JOB})], [b"X"]), base=BASE,
                    sleep=sleep, now=now, timeout_s=60, poll_s=5)


def test_new_in_dr4_newly_split_pair_is_new():
    """One DR3 source that DR4 resolves into two 0.6 arcsec apart: one of the two is new (one-to-one matching)."""
    new = g.new_in_dr4([row(1, g=16.0), row(2, dra_as=0.6, g=18.5)], [row(1, g=16.0)], [])
    assert [r["source_id"] for r in new] == ["2"]


def test_new_in_dr4_crossmatch_pairs_are_consumed():
    """A DR3 source already taken by a crossmatch pair is not available for a position match."""
    xm = [{"source_id": "1", "dr3_source_id": "50", "probable_match": "true"}]
    new = g.new_in_dr4([row(1), row(2, dra_as=0.5, g=18)], [row(50)], xm)
    assert [r["source_id"] for r in new] == ["2"]


def test_cli_xmatch_query_lists_cone_ids(tmp_path, monkeypatch):
    seen = []
    run = fake_archive()
    monkeypatch.setattr(dc, "run_async", lambda adql, **kw: (seen.append(adql), run(adql))[1])
    dc.main(["--star", "kic-006699887", "--out", str(tmp_path)])
    xq = [q for q in seen if "dr3_neighbourhood" in q][0]
    assert "source_id IN (777,778,779)" in xq.replace(", ", ",") and "JOIN" not in xq


# --- final review fix pass ------------------------------------------------------------------------------------------

def test_new_in_dr4_brighter_duplicate_is_not_new():
    """C1: DR3 X pairs with DR4 A; B (brighter) is A's spurious duplicate 90 mas away and is the kept row."""
    dr4 = g.collapse_duplicates([row(1, g=18.0), row(3, dra_as=0.09, g=17.9)])
    xm = [{"source_id": "1", "dr3_source_id": "50", "probable_match": "true", "angular_distance": "5"}]
    assert g.new_in_dr4(dr4, [row(50, g=18.0)], xm) == []


def test_neighbour_table_skips_the_candidates_duplicate_twin():
    cand = row(1, g=16.3)
    kept = g.collapse_duplicates([cand, row(2, dra_as=0.05, g=16.2)])
    assert g.neighbour_table(kept, cand, [2165]) == []


def test_crossmatch_split_keeps_only_the_closest_pair():
    """C2: two DR4 sources both probable_match to one DR3 id: only the closer is matched, the other is new."""
    xm = [{"source_id": "1", "dr3_source_id": "50", "probable_match": "true", "angular_distance": "40"},
          {"source_id": "2", "dr3_source_id": "50", "probable_match": "true", "angular_distance": "600"}]
    new = g.new_in_dr4([row(1), row(2, dra_as=0.6, g=18)], [row(50)], xm)
    assert [r["source_id"] for r in new] == ["2"]


def test_find_candidate_prefers_closest_claim_and_counts_claims():
    xm = [{"source_id": "2", "dr3_source_id": "99", "probable_match": "true", "angular_distance": "600"},
          {"source_id": "1", "dr3_source_id": "99", "probable_match": "true", "angular_distance": "30"}]
    cand, how = g.find_candidate([row(2, dra_as=0.6), row(1)], "99", xm, RA0, DEC0)
    assert cand["source_id"] == "1" and how == "crossmatch"
    assert g.crossmatch_claims(xm, "99") == ["1", "2"]


def test_failed_nss_query_with_nss_origin_is_still_binary():
    """I2: null parallax, NSS astrometry origin, NSS query failed: binary by origin, incomplete recorded."""
    r = row(5, parallax="", pmra="", pmdec="", astrometry_origin="nss_two_body_orbit")
    a = g.astrometry(r, {}, failed=["nss_two_body_orbit"])
    assert a["binary_by_null_parallax"] is True and a["nss_incomplete"] == ["nss_two_body_orbit"]


@pytest.mark.parametrize("body", [
    b"",
    b"<html><head><title>Service Unavailable</title></head></html>",
    b'<VOTABLE><RESOURCE><INFO name="QUERY_STATUS" value="ERROR"/></RESOURCE></VOTABLE>',
    b'<?xml version="1.0"?><uws:job xmlns:uws="http://www.ivoa.net/xml/UWS/v1.0"/>',
])
def test_non_csv_result_is_an_error(body):
    """I3: a result that is not a CSV with a source_id header is an error, never zero rows."""
    s = FakeSession([Resp(303, headers={"Location": JOB})], [b"COMPLETED"], result=body)
    now, sleep = _clock()
    with pytest.raises(ServiceUnavailable):
        g.run_async("SELECT 1", session=s, base=BASE, sleep=sleep, now=now)


def test_brighter_neighbour_is_assessed_and_can_mimic():
    """A brighter neighbour needs an even shallower eclipse than an equal one, so it can mimic (never False)."""
    cand = row(1, g=16.2)
    n = g.neighbour_table([cand, row(2, dra_as=11, g=12.8)], cand, [2165])[0]
    assert n["required_depth"] == [pytest.approx(2165e-6 * (1 + 10 ** (0.4 * -3.4)), abs=1e-9)]
    assert n["can_mimic"] == [True]


def test_neighbour_needing_more_than_total_eclipse_cannot_mimic():
    cand = row(1, g=12.0)
    n = g.neighbour_table([cand, row(2, dra_as=11, g=20.0)], cand, [2165])[0]
    assert n["required_depth"][0] > 1.0 and n["can_mimic"] == [False]


# --- DR4 all-source tables (sources not in gaia_source) ---------------------------------------------------------------

def ast(sid, dra_as=0.0, quality=0, spurious=0, in_gs="false", **kw):
    r = {"source_id": str(sid), "ra": str(RA0 + dra_as * AS / 0.7411), "dec": str(DEC0), "in_gaia_source": in_gs,
         "quality_flag": str(quality), "spurious_class": str(spurious), "astrometric_params": "3",
         "matched_transits": "2", "visibility_periods_used": "2"}
    r.update({k: str(v) for k, v in kw.items()})
    return r


def test_decode_quality_and_spurious_bits():
    """ESA data model 25.2.1: quality_flag 21 = bits 0, 2, 4; spurious_class 16 = bit 4 (bright-source spike)."""
    assert g.decode_bits(21, g.QUALITY_BITS) == ["position_error_gt_100mas", "lt_5_fov_transits", "spurious_candidate"]
    assert g.decode_bits(16, g.SPURIOUS_BITS) == ["bright_source_spike"]
    assert g.decode_bits(0, g.QUALITY_BITS) == [] and g.decode_bits(None, g.QUALITY_BITS) == []


def test_all_source_only_keeps_sources_missing_from_gaia_source():
    cand = row(1, g=16.0)
    rows = [ast(1, in_gs="true"), ast(2, dra_as=3, in_gs="true"), ast(3, dra_as=0.75), ast(4, dra_as=-5)]
    out = g.all_source_only(rows, [], cand, [2165.0])
    assert [r["source_id"] for r in out] == ["3", "4"] and out[0]["sep_arcsec"] == pytest.approx(0.75, abs=0.01)


def test_all_source_only_status_precedence():
    cand = row(1)
    rows = [ast(2, 1, quality=21, spurious=16), ast(3, 2, quality=8), ast(4, 3, quality=5),
            ast(5, 4, spurious=8), ast(6, 5, quality=24)]
    st = {r["source_id"]: r["status"] for r in g.all_source_only(rows, [], cand, [2165.0])}
    assert st == {"2": "flagged_spurious", "3": "duplicate", "4": "unflagged", "5": "flagged_spurious",
                  "6": "duplicate"}


def test_all_source_only_depth_from_photometry():
    cand = row(1, g=16.26)
    phot = [{"source_id": "2", "phot_g_mean_mag": "21.17", "raw_g_mean_mag": "21.0", "bp_rp": ""},
            {"source_id": "3", "phot_g_mean_mag": "", "raw_g_mean_mag": "20.5", "bp_rp": ""}]
    out = {r["source_id"]: r for r in g.all_source_only([ast(2, 0.75), ast(3, 2), ast(4, 3)], phot, cand, [2165.0])}
    assert out["2"]["G"] == 21.17 and out["2"]["g_column"] == "phot_g_mean_mag"
    assert out["2"]["required_depth"][0] == pytest.approx(g.required_depth(2165.0, 21.17 - 16.26))
    assert out["2"]["can_mimic"] == [True]
    assert out["3"]["G"] == 20.5 and out["3"]["g_column"] == "raw_g_mean_mag"
    assert out["4"]["G"] is None and out["4"]["can_mimic"] == [None]


def test_all_source_summary_counts():
    cand = row(1)
    rows = [ast(2, 1, quality=21, spurious=16), ast(3, 2, quality=8), ast(4, 3, quality=5), ast(5, 4)]
    phot = [{"source_id": "4", "phot_g_mean_mag": "20.0"}, {"source_id": "5", "phot_g_mean_mag": "30.0"}]
    s = g.all_source_summary(g.all_source_only(rows, phot, cand, [2165.0]))
    assert s == {"total": 4, "flagged_spurious": 1, "duplicate": 1, "unflagged": 2, "unflagged_can_mimic": 1,
                 "unflagged_within_2arcsec": 0}


def fake_archive_all_source(fail=()):
    base = fake_archive(fail)
    rows = [ast(777, in_gs="true"), ast(9001, 0.75, quality=21, spurious=16), ast(9002, 14.6, quality=5)]
    acols = list(rows[0])
    phot = [{"source_id": "9001", "phot_g_mean_mag": "21.17"}, {"source_id": "9002", "phot_g_mean_mag": "21.2"}]

    def run(adql, **kw):
        for key in fail:
            if key in adql:
                raise ServiceUnavailable(f"fake failure for {key}")
        if "gaiadr4.all_source_astrometry" in adql:
            return _csv(rows, acols)
        if "gaiadr4.all_source_photometry" in adql:
            assert "9001" in adql and "777" not in adql
            return _csv(phot, ["source_id", "phot_g_mean_mag"])
        return base(adql, **kw)
    return run


def test_cli_reports_all_source_only(tmp_path, monkeypatch):
    monkeypatch.setattr(dc, "run_async", fake_archive_all_source())
    assert dc.main(["--star", "kic-006699887", "--out", str(tmp_path)]) == 0
    res = json.loads((tmp_path / "results.json").read_text())
    assert [r["source_id"] for r in res["all_source_only"]] == ["9001", "9002"]
    assert res["all_source_only"][0]["status"] == "flagged_spurious"
    assert res["all_source_summary"]["total"] == 2 and res["all_source_summary"]["unflagged_can_mimic"] == 1
    man = json.loads((tmp_path / "archive-proof" / "manifest.json").read_text())
    assert {"all_source_cone", "all_source_phot"} <= set(man)


def test_cli_all_source_failure_is_skipped_not_empty(tmp_path, monkeypatch):
    monkeypatch.setattr(dc, "run_async", fake_archive_all_source(fail=("gaiadr4.all_source_astrometry",)))
    assert dc.main(["--star", "kic-006699887", "--out", str(tmp_path)]) == 0
    res = json.loads((tmp_path / "results.json").read_text())
    assert res["all_source_only"] == "skipped: all_source_cone failed" and "all_source_cone" in res["errors"]
    assert res["neighbours"]
