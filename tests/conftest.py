"""Test isolation (Phase 1, 20 Dec 2026).

Before this file existed, whichever test module pytest imported first decided where screener.config pointed, and the
offline pipeline smoke test ran against the live data/ folder: it rewrote data/rotation_book.json and fund_prev.json
and left later tests reading a polluted book (test_book 4 == 1, test_corebook 10 == 1).

Now config is pinned to a throwaway folder before any module is imported, and every test (except the offline smoke
test, which reads back what its own module-level run wrote) gets a fresh, empty DATA_DIR and DOCS_DIR.
Tests that need the live state read a copy via the `live_copy` fixture; nothing can write to data/ or docs/.
"""
import os
import shutil
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SESSION = tempfile.mkdtemp(prefix="wave-tests-")
os.environ["DATA_DIR"] = os.path.join(_SESSION, "data")
os.environ["DOCS_DIR"] = os.path.join(_SESSION, "docs")
os.makedirs(os.environ["DOCS_DIR"], exist_ok=True)
os.makedirs(os.environ["DATA_DIR"], exist_ok=True)

from screener import config as C  # noqa: E402

SHARED_STATE_MODULES = {"test_offline"}


@pytest.fixture(autouse=True)
def _isolated_dirs(request, tmp_path, monkeypatch):
    if request.module.__name__.split(".")[-1] in SHARED_STATE_MODULES:
        yield
        return
    d, docs = tmp_path / "data", tmp_path / "docs"
    d.mkdir()
    docs.mkdir()
    monkeypatch.setattr(C, "DATA_DIR", str(d))
    monkeypatch.setattr(C, "DOCS_DIR", str(docs))
    monkeypatch.setenv("DATA_DIR", str(d))
    monkeypatch.setenv("DOCS_DIR", str(docs))
    yield


@pytest.fixture
def live_copy(tmp_path):
    """Read-only snapshot of the published repo state (data/ and docs/*.json) in a temp folder."""
    out = tmp_path / "live"
    shutil.copytree(os.path.join(ROOT, "data"), out / "data")
    (out / "docs").mkdir()
    for f in os.listdir(os.path.join(ROOT, "docs")):
        if f.endswith(".json"):
            shutil.copy(os.path.join(ROOT, "docs", f), out / "docs" / f)
    return out


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_SESSION, ignore_errors=True)
