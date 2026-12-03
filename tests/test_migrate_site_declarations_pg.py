"""The active-policy and active-id reads of scripts/migrate_site_declarations.py, on a real server.

require_nation_only() decides whether a plan may be made at all, from one SQL
statement over label_policy_held. The offline tests answer it from a stand-in;
here the script's own psql arguments run against Postgres. Only the kubectl
part of the command is replaced by the test's connection.

Needs OPENDDIL_TEST_PG_DSN; without it the tests skip, and with it they never do.
Each test uses a database of its own and drops it.
"""
import json
import os
import pathlib
import subprocess
import sys
import uuid

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

import migrate_site_declarations as m  # noqa: E402

DSN = os.environ.get("OPENDDIL_TEST_PG_DSN")
pytestmark = pytest.mark.skipif(not DSN, reason="OPENDDIL_TEST_PG_DSN is not set")

# openddil-stack, migration 20261203000000_label_policy_held.sql: the table and
# its one-active index, without the parts this read does not touch.
HELD = """
CREATE TABLE "public"."label_policy_held" (
  "policy_id" text NOT NULL,
  "declared_at" timestamptz NOT NULL,
  "declaration" jsonb NOT NULL,
  "policy_identifier" text NULL,
  "exports_4774" boolean NOT NULL,
  "review_period" text NULL,
  "supersedes" text NULL,
  "declared_by" text NOT NULL,
  "reason" text NOT NULL,
  "active" boolean NOT NULL DEFAULT false,
  PRIMARY KEY ("policy_id", "declared_at"),
  CONSTRAINT "label_policy_held_id_check"
    CHECK ("declaration" ->> 'policy_id' IS NOT DISTINCT FROM "policy_id")
);
CREATE UNIQUE INDEX "label_policy_held_one_active"
  ON "public"."label_policy_held" ("active") WHERE "active";
"""
NATION = {"name": "nation", "type": "permissive", "vocabulary": ["ATL", "BDR"], "has_author": True}
HOLDER = {"name": "data_rights_holder", "type": "restrictive", "vocabulary": ["H1"]}
REGION = {"name": "handling", "type": "exclusionary", "vocabulary": ["X1"]}


def _psql(dsn, *args):
    return subprocess.run(["psql", "-X", "-d", dsn, "-v", "ON_ERROR_STOP=1", *args],
                          capture_output=True, text=True)


class LocalKube(m.Kube):
    """Kube.psql as the script has it; the exec goes to the test's server."""

    def __init__(self, dsn):
        super().__init__("no-context", "no-namespace")
        self.dsn = dsn

    def _run(self, *args):
        head = ("exec", "pg-0", "--", "psql", "-U", "openddil", "-d", "openddil")
        assert args[:len(head)] == head, args
        p = subprocess.run(["psql", "-X", "-d", self.dsn, *args[len(head):]],
                           capture_output=True, text=True)
        if p.returncode != 0:
            raise m.Refusal(f"psql: {p.stderr.strip()}")
        return p.stdout


@pytest.fixture
def db():
    name = "migrate_site_" + uuid.uuid4().hex[:12]
    p = _psql(DSN, "-c", f"CREATE DATABASE {name}")
    assert p.returncode == 0, p.stderr
    try:
        yield DSN.rsplit("/", 1)[0] + "/" + name
    finally:
        _psql(DSN, "-c", f"DROP DATABASE IF EXISTS {name}")


def _hold(dsn, *policies):
    """Each policy is (id, declared_at, dimensions, active)."""
    sql = HELD
    for pid, at, dims, active in policies:
        decl = json.dumps({"policy_id": pid, "dimensions": dims})
        assert "'" not in decl + pid
        sql += ("INSERT INTO label_policy_held (policy_id, declared_at, declaration, exports_4774, "
                f"declared_by, reason, active) VALUES ('{pid}', '{at}', '{decl}', false, 'p', 'r', "
                f"{'true' if active else 'false'});\n")
    p = _psql(dsn, "-c", sql)
    assert p.returncode == 0, p.stderr
    return LocalKube(dsn)


T1, T2 = "2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z"


def test_a_nation_only_active_policy_goes_on_and_gives_one_row_with_no_name(db):
    kube = _hold(db, ("pol:1", T1, [NATION], True))
    assert kube.psql("pg-0", m.ACTIVE_DIMS) == "pol:1\t\n"
    m.require_nation_only(kube, ["pg-0"])


def test_an_active_second_dimension_is_refused_and_named(db):
    kube = _hold(db, ("pol:1", T1, [NATION], False), ("pol:2", T2, [NATION, HOLDER, REGION], True))
    assert kube.psql("pg-0", m.ACTIVE_DIMS) == "pol:2\tdata_rights_holder\npol:2\thandling\n"
    with pytest.raises(m.Refusal) as r:
        m.require_nation_only(kube, ["pg-0"])
    assert "pol:2" in r.value.reason and "data_rights_holder, handling" in r.value.reason


def test_a_second_dimension_that_is_held_but_not_active_goes_on(db):
    kube = _hold(db, ("pol:1", T1, [NATION], True), ("pol:2", T2, [NATION, HOLDER], False))
    assert kube.psql("pg-0", m.ACTIVE_DIMS) == "pol:1\t\n"
    m.require_nation_only(kube, ["pg-0"])


def test_no_active_policy_gives_no_row_and_goes_on(db):
    kube = _hold(db, ("pol:2", T2, [NATION, HOLDER], False))
    assert kube.psql("pg-0", m.ACTIVE_DIMS) == ""
    m.require_nation_only(kube, ["pg-0"])


def test_a_store_without_the_table_is_refused(db):
    with pytest.raises(m.Refusal) as r:
        m.require_nation_only(LocalKube(db), ["pg-0"])
    assert "no label_policy_held table" in r.value.reason


def test_a_declaration_whose_dimensions_are_not_a_list_is_refused(db):
    kube = _hold(db, ("pol:1", T1, {"nation": 1}, True))
    with pytest.raises(m.Refusal):
        m.require_nation_only(kube, ["pg-0"])


# openddil-stack, migration 20261205000000_site_declaration.sql: the columns this read uses.
SITE = """
CREATE TABLE "public"."site_declaration" (
  "declaration_id" text NOT NULL PRIMARY KEY,
  "status" text NOT NULL CHECK (status IN ('active', 'withdrawn')),
  "owning_tier" text NOT NULL
);
"""


def test_the_active_ids_are_read_by_tier_and_a_hidden_one_is_refused(db):
    p = _psql(db, "-c", SITE + "INSERT INTO site_declaration VALUES ('sd:b', 'active', 'region-a'), "
              "('sd:a', 'active', 'region-a'), ('sd:c', 'withdrawn', 'region-a'), ('sd:d', 'active', 'root');")
    assert p.returncode == 0, p.stderr
    kube = LocalKube(db)
    assert kube.psql("pg-0", m.ACTIVE_IDS) == "region-a\tsd:a\nregion-a\tsd:b\nroot\tsd:d\n"
    shown = [{"declaration_id": i, "status": "active"} for i in ("sd:a", "sd:b")]
    m.require_all_visible(kube, ["pg-0"], {"u": {"owning_tier": "region-a", "declarations": shown}})
    with pytest.raises(m.Refusal) as r:
        m.require_all_visible(kube, ["pg-0"], {"u": {"owning_tier": "region-a", "declarations": shown[:1]}})
    assert r.value.reason == "declarations_withheld_from_subject: tier region-a: 1"
