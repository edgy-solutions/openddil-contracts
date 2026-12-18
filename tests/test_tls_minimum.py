"""TLS floor: helper behaviour and a repo-wide guard against bare contexts."""
import pathlib
import re
import ssl
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from tls_context import tls_context  # noqa: E402

HELPER = ROOT / "scripts" / "tls_context.py"
SKIP_DIRS = {"tests", "node_modules", ".venv", ".git", "gen"}
PATTERN = re.compile(r"ssl\.(create_default_context|SSLContext)\(")
MARKER = "# tls-minimum: set inline"


def test_helper_minimum_and_verify():
    ctx = tls_context()
    assert ctx.minimum_version == ssl.TLSVersion.TLSv1_2
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True


def _sources():
    for p in ROOT.rglob("*.py"):
        rel = p.relative_to(ROOT)
        if SKIP_DIRS & set(rel.parts) or p == HELPER or p.name.startswith("test_"):
            continue
        yield p


def test_no_bare_ssl_contexts():
    bad = []
    for p in _sources():
        lines = p.read_text(encoding="utf-8").splitlines()
        for i, ln in enumerate(lines):
            if ln.lstrip().startswith("#") or not PATTERN.search(ln):
                continue
            window = lines[max(0, i - 3): i + 4]
            marked = any(MARKER in w for w in window)
            has_min = any("minimum_version" in w and MARKER not in w for w in window)
            if not (marked and has_min):
                bad.append(f"{p.relative_to(ROOT)}:{i + 1}")
    assert not bad, f"use tls_context() or mark an inline minimum: {bad}"
