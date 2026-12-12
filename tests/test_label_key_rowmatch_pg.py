"""Real-Postgres no-change test for scripts/label_key_rowmatch.py.

Runs one full read_store against a real Postgres with seeded rows and proves
the run changes nothing, and that the server itself refuses a write even past
the script's own SELECT check. CI only: it needs OPENDDIL_ROWMATCH_PG and the
standard libpq environment (PGHOST, PGPORT, PGUSER, PGPASSWORD, PGDATABASE).
Without OPENDDIL_ROWMATCH_PG the module is skipped; with
OPENDDIL_ROWMATCH_PG_REQUIRED=1 a missing gate or a missing psql is a failure.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "lib" / "python"))

import label_key_rowmatch as rm  # noqa: E402
from openddil_labels import compile_lk1  # noqa: E402

REQUIRED = os.environ.get("OPENDDIL_ROWMATCH_PG_REQUIRED") == "1"


def _unavailable(reason: str):
    if REQUIRED:
        pytest.fail(reason, pytrace=False)
    pytest.skip(reason, allow_module_level=True)


if os.environ.get("OPENDDIL_ROWMATCH_PG", "").strip().lower() in ("", "0", "false", "no"):
    _unavailable("OPENDDIL_ROWMATCH_PG is not set")
if shutil.which("psql") is None:
    _unavailable("psql is not on PATH")

POLICY = "example.policy"
SET_RO = "SET default_transaction_read_only = on"
KUBECTL_PREFIX = ["kubectl", "--context", "ctx", "-n", "ns", "exec", "pod", "--"]
COMPOSITE = "asset_declaration"
QUOTED_ID = "o'brien"
VIEWERS = {"atl": ["ATL"], "bdr": ["BDR"], "crd": ["CRD"], "none": []}

# (suffix, originator, release, keyed). release None means NULL.
SEED_ROWS = (
    ("a", "ATL", None, True),
    ("b", "ATL", ["BDR"], True),
    ("c", "BDR", [], True),
    ("d", None, None, False),       # keyless, no originator, no release
    ("e", None, ["CRD"], False),    # Finding 5 row
    ("f", "ATL", None, False),      # keyless with an originator
)
F5_SUFFIXES = {"e"}


def admin(sql: str) -> str:
    """The test's own superuser connection. Not the Store under test."""
    p = subprocess.run(
        ["psql", "-X", "-v", "ON_ERROR_STOP=1", "-tA", "-F", "\t", "-c", sql],
        capture_output=True, text=True)
    assert p.returncode == 0, f"admin psql exited {p.returncode}"
    return p.stdout


def _lit(s):
    return "NULL" if s is None else rm.sql_str(s)


def _arr(rel):
    if rel is None:
        return "NULL"
    return "ARRAY[" + ", ".join(rm.sql_str(r) for r in rel) + "]::text[]"


def _row_id(table, suffix):
    if table == "inventory_items" and suffix == "a":
        return QUOTED_ID
    return f"{table}-{suffix}"


def _pk_values(table, suffix):
    rid = _row_id(table, suffix)
    return ["s1", rid] if table == COMPOSITE else [rid]


def seed_rows():
    """[(table, suffix, pk_values, originator, release, key_or_None)]"""
    out = []
    for t in rm.TABLES:
        for suffix, orig, rel, keyed in SEED_ROWS:
            key = None
            if keyed:
                key = compile_lk1(POLICY, orig, rel)[0]
            out.append((t, suffix, _pk_values(t, suffix), orig, rel, key))
    return out


def seeded_labels():
    labels = {}
    for suffix, orig, rel, keyed in SEED_ROWS:
        if keyed:
            k, body = compile_lk1(POLICY, orig, rel)
            labels[k] = body
    return labels


def seed_sql() -> str:
    stmts = [f'DROP TABLE IF EXISTS "{t}"' for t in rm.TABLES]
    stmts += ["DROP TABLE IF EXISTS planted", "DROP TABLE IF EXISTS label_registry",
              "DROP TABLE IF EXISTS label_policy",
              "CREATE TABLE label_policy (policy_id text PRIMARY KEY)",
              f"INSERT INTO label_policy VALUES ({rm.sql_str(POLICY)})",
              "CREATE TABLE label_registry (label_key text PRIMARY KEY, label jsonb NOT NULL)"]
    for k, body in sorted(seeded_labels().items()):
        stmts.append("INSERT INTO label_registry VALUES "
                     f"({rm.sql_str(k)}, {rm.sql_str(json.dumps(body))}::jsonb)")
    for t in rm.TABLES:
        if t == COMPOSITE:
            head = "site text, id text, PRIMARY KEY (site, id)"
        else:
            head = "id text PRIMARY KEY"
        stmts.append(f'CREATE TABLE "{t}" ({head}, originator_nation text, '
                     "releasable_to text[], label_key text, label jsonb)")
    for t, suffix, pkv, orig, rel, key in seed_rows():
        label = "NULL"
        if key is not None:
            label = rm.sql_str(json.dumps(compile_lk1(POLICY, orig, rel)[1])) + "::jsonb"
        cols = "site, id" if t == COMPOSITE else "id"
        vals = ", ".join(rm.sql_str(v) for v in pkv)
        stmts.append(f'INSERT INTO "{t}" ({cols}, originator_nation, releasable_to, '
                     f"label_key, label) VALUES ({vals}, {_lit(orig)}, {_arr(rel)}, "
                     f"{_lit(key)}, {label})")
    return "; ".join(stmts)


def snap() -> dict:
    out = {}
    for t in ("label_policy", "label_registry") + tuple(rm.TABLES):
        out[t] = admin("SELECT count(*), md5(coalesce(string_agg(t::text, E'\\n' "
                       f'ORDER BY t::text), \'\')) FROM "{t}" t').strip()
    out["__tables__"] = admin("SELECT coalesce(string_agg(tablename, ',' ORDER BY tablename), '') "
                              "FROM pg_tables WHERE schemaname = 'public'").strip()
    return out


@pytest.fixture
def world():
    admin(seed_sql())
    calls = []

    def local_run(argv):
        assert argv[:len(KUBECTL_PREFIX)] == KUBECTL_PREFIX, "argv lacks the kubectl prefix"
        calls.append(list(argv))
        return rm.default_run(argv[argv.index("psql"):])

    st = rm.Store("ctx", "ns", "pod", os.environ["PGDATABASE"], os.environ["PGUSER"],
                  run=local_run)
    return SimpleNamespaceWorld(st, calls)


class SimpleNamespaceWorld:
    def __init__(self, st, calls):
        self.st, self.calls = st, calls


def _diff_keys(a, b):
    return sorted(k for k in a if a[k] != b.get(k)) + sorted(k for k in b if k not in a)


def test_a_full_read_changes_nothing(world):
    st = world.st
    before = snap()
    out = rm.read_store(st, VIEWERS)
    after = snap()
    assert after == before, f"changed: {_diff_keys(before, after)}"

    labels = seeded_labels()
    rows = seed_rows()
    assert out["policy"]["present"] is True
    assert out["registry"]["n"] == len(labels), "registry count"
    assert out["registry"]["disagree_with_lk1"] == []

    per_table = len(SEED_ROWS)
    for t in rm.TABLES:
        assert out["tables"][t]["total"] == per_table, f"{t}: total"

    want_f5 = {(t, rm.compact([str(v) for v in pkv]))
               for (t, suffix, pkv, o, r, k) in rows if suffix in F5_SUFFIXES}
    got_f5 = {(r["table"], r["pk"]) for r in out["no_originator_rows"]}
    assert len(out["no_originator_rows"]) == len(want_f5), "F5 count"
    assert got_f5 == want_f5, "F5 rows differ"

    for name, nations in VIEWERS.items():
        for t in rm.TABLES:
            want = sorted({rm.compact([str(v) for v in pkv])
                           for (tt, suffix, pkv, o, r, k) in rows
                           if tt == t and rm.predicate_admits(o, r, nations)})
            got = out["viewers"][name]["tables"][t]["by_predicate"]
            assert got == want, f"{name}/{t}: by_predicate differs ({len(got)} vs {len(want)})"

    assert world.calls, "no psql call was recorded"
    for argv in world.calls:
        assert argv[-4] == "-c" and argv[-3] == SET_RO and argv[-2] == "-c", \
            "a call lacked the read-only SET before the query"


def test_the_server_refuses_a_write_the_script_check_lets_through(world):
    before = snap()
    sql = "WITH gone AS (DELETE FROM label_registry RETURNING 1) SELECT count(*) FROM gone"
    with pytest.raises(rm.Refusal) as e:
        world.st.psql(sql)
    assert "read-only transaction" in str(e.value)
    assert snap() == before


def test_the_server_refuses_a_planted_write_past_the_python_check(world):
    st = world.st
    before = snap()
    planted = (
        "INSERT INTO label_policy VALUES ('planted')",
        "UPDATE inventory_items SET originator_nation = 'CRD'",
        "CREATE TABLE planted (a int)",
    )
    for sql in planted:
        with pytest.raises(rm.Refusal) as e:
            st.run(st.argv + ["-c", SET_RO, "-c", sql])
        assert "read-only transaction" in str(e.value), sql.split()[0]
    assert snap() == before


def test_the_snapshot_sees_a_write(world):
    st = world.st
    before = snap()
    sql = "WITH gone AS (DELETE FROM label_registry RETURNING 1) SELECT count(*) FROM gone"
    st.run(st.argv + ["-c", sql])
    mid = snap()
    assert _diff_keys(before, mid) == ["label_registry"], f"changed: {_diff_keys(before, mid)}"

    st.run(st.argv + ["-c", "UPDATE inventory_items SET originator_nation = 'CRD'"])
    end = snap()
    assert _diff_keys(mid, end) == ["inventory_items"]
    count_b, md5_b = mid["inventory_items"].split("\t")
    count_e, md5_e = end["inventory_items"].split("\t")
    assert count_b == count_e, "inventory_items: count changed"
    assert md5_b != md5_e, "inventory_items: md5 unchanged"
