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


# --------------------------------------------------------------------------
# The guard's other forms: `from ssl import ...` and a bare urlopen
# --------------------------------------------------------------------------
import ast  # noqa: E402
import importlib.util  # noqa: E402
import urllib.request  # noqa: E402

CONTEXT_MAKERS = {"create_default_context", "SSLContext"}


def _ssl_names(tree):
    """Names bound to ssl's context makers by `from ssl import ...` (with `as`), and names bound to the ssl module."""
    makers, modules = set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom) and n.module == "ssl":
            makers |= {a.asname or a.name for a in n.names if a.name in CONTEXT_MAKERS}
        elif isinstance(n, ast.Import):
            modules |= {a.asname or a.name for a in n.names if a.name == "ssl"}
    return makers, modules


def import_form_calls(text):
    """Line numbers of calls that build a context from a name imported out of ssl (`from ssl import create_default_context`)."""
    tree = ast.parse(text)
    makers, _ = _ssl_names(tree)
    return sorted(n.lineno for n in ast.walk(tree)
                  if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in makers)


def urlopen_without_context(text):
    """Line numbers of urlopen calls (any spelling) with no context= keyword."""
    tree = ast.parse(text)
    out = []
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        f = n.func
        name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
        if name == "urlopen" and not any(k.arg == "context" for k in n.keywords):
            out.append(n.lineno)
    return sorted(out)


def _marked(lines, lineno):
    window = lines[max(0, lineno - 4): lineno + 3]
    return any(MARKER in w for w in window) and any("minimum_version" in w and MARKER not in w for w in window)


def test_guard_sample_from_ssl_import_form():
    positive = "from ssl import create_default_context\nctx = create_default_context()\n"
    aliased = "from ssl import SSLContext as C\nctx = C()\n"
    negative_other_name = "from ssl import TLSVersion\nctx = make_context()\n"
    negative_unrelated = "def create_default_context():\n    pass\nctx = create_default_context()\n"
    assert import_form_calls(positive) == [2]
    assert import_form_calls(aliased) == [2]
    assert import_form_calls(negative_other_name) == []
    assert import_form_calls(negative_unrelated) == []
    # a marked inline minimum clears the form, as it does for the `ssl.` spelling
    ok = ("from ssl import create_default_context, TLSVersion\n"
          "ctx = create_default_context()\n"
          "# tls-minimum: set inline\n"
          "ctx.minimum_version = TLSVersion.TLSv1_2\n")
    assert import_form_calls(ok) == [2] and _marked(ok.splitlines(), 2)
    assert not _marked(positive.splitlines(), 2)


def test_guard_sample_bare_urlopen():
    positive = "import urllib.request\nurllib.request.urlopen(url, timeout=5)\n"
    positive_name = "from urllib.request import urlopen\nurlopen(req)\n"
    negative = "import urllib.request\nurllib.request.urlopen(url, timeout=5, context=ctx)\n"
    negative_name = "from urllib.request import urlopen\nurlopen(req, context=tls_context())\n"
    assert urlopen_without_context(positive) == [2]
    assert urlopen_without_context(positive_name) == [2]
    assert urlopen_without_context(negative) == []
    assert urlopen_without_context(negative_name) == []
    assert urlopen_without_context("x = opener.open(url)\n") == []


def test_no_import_form_contexts_and_no_bare_urlopen():
    bad_import, bad_open = [], []
    for p in _sources():
        text = p.read_text(encoding="utf-8")
        lines = text.splitlines()
        rel = p.relative_to(ROOT)
        bad_import += [f"{rel}:{n}" for n in import_form_calls(text) if not _marked(lines, n)]
        bad_open += [f"{rel}:{n}" for n in urlopen_without_context(text)]
    assert not bad_import, f"use tls_context() or mark an inline minimum: {bad_import}"
    assert not bad_open, f"pass context=tls_context(): {bad_open}"


# --------------------------------------------------------------------------
# Each real call site: the context it builds or passes
# --------------------------------------------------------------------------

class _Resp:
    status = 200
    headers = {}

    def __init__(self, body=b""):
        self.body = body

    def read(self):
        return self.body

    def getcode(self):
        return 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _capture(monkeypatch, body=b""):
    seen = []

    def fake(req, *a, **k):
        seen.append(k)
        return _Resp(body)

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    return seen


def _assert_floor(ctx):
    assert isinstance(ctx, ssl.SSLContext)
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True
    assert ctx.minimum_version == ssl.TLSVersion.TLSv1_2


def test_site_label_key_rowmatch_http_get(monkeypatch):
    import label_key_rowmatch as lk
    seen = _capture(monkeypatch)
    lk.http_get("https://x/y", {})
    _assert_floor(seen[0]["context"])


def test_site_migrate_pep_context(monkeypatch, tmp_path):
    import migrate_site_declarations as mig
    cookie = tmp_path / "cookie"
    cookie.write_text("c\n", encoding="utf-8")
    pep = mig.Pep("https://pep", cookie, None)
    _assert_floor(pep.ctx)
    seen = _capture(monkeypatch, b"{}")
    pep._req("GET")
    assert seen[0]["context"] is pep.ctx


def test_site_migrate_read_metric(monkeypatch):
    import migrate_site_declarations as mig
    seen = _capture(monkeypatch, b"")
    mig.read_metric("https://m/metrics", "name")
    _assert_floor(seen[0]["context"])


def test_site_check_ontology_siso_fetch(monkeypatch):
    spec = importlib.util.spec_from_file_location("check_ontology_siso", ROOT / "scripts" / "check-ontology-siso.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    seen = _capture(monkeypatch, b"not the pinned bytes")
    try:
        mod.fetch_siso(None)
    except SystemExit:
        pass  # the digest check fails on the stub body, after the fetch
    _assert_floor(seen[0]["context"])


def test_site_restate_subscriptions_inline_context(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    import bootstrap.restate_subscriptions as rs
    seen = _capture(monkeypatch)
    rs._http_request("GET", "https://restate/x")
    _assert_floor(seen[0]["context"])
