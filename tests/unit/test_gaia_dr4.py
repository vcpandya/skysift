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
