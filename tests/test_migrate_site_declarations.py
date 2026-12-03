"""Offline tests for scripts/migrate_site_declarations.py.

Only the pure parts: reading sources out of pod specs, translation, overlap,
the census diff, the prediction and its hash check, the session file. The
withheld check also runs through plan and load, over a stand-in cluster and a
stand-in PEP. The real cluster and HTTP paths have never run, and nothing here
pretends otherwise.
"""
import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

import migrate_site_declarations as m  # noqa: E402

BOX_A = {"south": 10, "west": 10, "north": 20, "east": 20}
BOX_B = {"south": 15, "west": 15, "north": 25, "east": 25}
BOX_FAR = {"south": 30, "west": 30, "north": 40, "east": 40}


def pod(name, env, mounts=(), phase="Running"):
    return {"metadata": {"name": name}, "status": {"phase": phase},
            "spec": {"containers": [{
                "name": "c", "env": [{"name": k, "value": v} for k, v in env.items()],
                "volumeMounts": [{"mountPath": p} for p in mounts]}]}}


def rules(overrides=None, rules_=None):
    return json.dumps({"overrides": overrides or {}, "rules": rules_ or []})


def src(**kw):
    base = {"edges": ["edge-a"], "ingest": {}, "sim": None, "document": {}}
    base.update(kw)
    return base


class SourcesFromPods(unittest.TestCase):
    def test_reads_ingest_rules_per_edge_and_collapses_replicas(self):
        r = rules(rules_=[{"name": "box", "nation": "ATL", "match": {"geofence": BOX_A}}])
        env = {"OPENDDIL_EDGE_ID": "edge-a", "DIS_NATION_RULES": r}
        got = m.sources_from_pods({"items": [pod("i-1", env), pod("i-2", env)]})
        self.assertEqual(got["ingest"], {"edge-a": r})
        self.assertEqual(got["edges"], ["edge-a"])

    def test_two_different_rule_sets_at_one_edge_refuse(self):
        a = {"OPENDDIL_EDGE_ID": "edge-a", "DIS_NATION_RULES": rules()}
        b = {"OPENDDIL_EDGE_ID": "edge-a", "DIS_NATION_RULES": rules({"dis:1:1:1": "ATL"})}
        with self.assertRaises(m.Refusal):
            m.sources_from_pods({"items": [pod("i-1", a), pod("i-2", b)]})

    def test_value_from_refuses(self):
        p = pod("i-1", {"OPENDDIL_EDGE_ID": "edge-a"})
        p["spec"]["containers"][0]["env"].append(
            {"name": "DIS_NATION_RULES", "valueFrom": {"configMapKeyRef": {}}})
        with self.assertRaises(m.Refusal):
            m.sources_from_pods({"items": [p]})

    def test_not_running_pods_are_ignored(self):
        env = {"OPENDDIL_EDGE_ID": "edge-a", "DIS_NATION_RULES": rules()}
        got = m.sources_from_pods({"items": [pod("i-1", env, phase="Pending")]})
        self.assertEqual(got["ingest"], {})

    def test_finds_ontology_mounts_and_sim(self):
        got = m.sources_from_pods({"items": [
            pod("map", {}, mounts=["/ontology"]),
            pod("sim", {"LOGISTICS_SIM_CONFIG_PATH": "/etc/sim.yaml"})]})
        self.assertEqual(got["ontology_pods"], [("map", "c")])
        self.assertEqual(got["sim"][0]["pod"], "sim")


class SimDefaults(unittest.TestCase):
    def test_env_wins_over_yaml(self):
        d = m.sim_defaults({"LOGISTICS_SIM_RELEASABILITY_EDGE_DEFAULTS": "edge-a=ATL"},
                           {"releasability_edge_defaults": {"edge-a": "BDR"}}, {})
        self.assertEqual(d["edge_defaults"], {"edge-a": "ATL"})

    def test_bad_pair_refuses(self):
        with self.assertRaises(m.Refusal):
            m.sim_defaults({"LOGISTICS_SIM_RELEASABILITY_EDGE_DEFAULTS": "edge-a"}, {}, {})

    def test_sites_carry_their_nation(self):
        d = m.sim_defaults({}, {"parts_availability": {"sites": {"s1": {"nation": "BDR"}}}}, {})
        self.assertEqual(d["sites"], {"s1": "BDR"})


class Translate(unittest.TestCase):
    V = ["ATL", "BDR"]

    def test_rule_becomes_rule_scoped_to_its_edge_and_entity_records(self):
        r = rules(rules_=[{"name": "box", "nation": "ATL", "match": {"geofence": BOX_A}}])
        out = m.translate(src(ingest={"edge-a": r}), self.V)
        (d,) = out["declarations"]
        self.assertEqual(d["kind"], "rule")
        self.assertEqual(d["scope"], {"kind": "edge", "id": "edge-a", "records": ["entity"]})
        self.assertEqual(d["labels"], {"originator_nation": "ATL", "releasable_to": []})

    def test_override_with_nation_is_for_a_person_not_written(self):
        out = m.translate(src(ingest={"edge-a": rules({"dis:1:1:7": "BDR"})}), self.V)
        self.assertEqual(out["declarations"], [])
        self.assertEqual(out["for_person"][0]["asset_id"], "dis:1:1:7")

    def test_override_exempt_becomes_exemption(self):
        out = m.translate(src(ingest={"edge-a": rules({"dis:1:1:7": "exempt"})}), self.V)
        self.assertEqual(out["declarations"][0]["kind"], "exemption")
        self.assertEqual(out["declarations"][0]["asset_id"], "dis:1:1:7")

    def test_override_against_a_different_file_row_refuses(self):
        doc = {"assets": {"dis:1:1:7": {"originator_nation": "ATL"}}}
        with self.assertRaises(m.Refusal):
            m.translate(src(ingest={"edge-a": rules({"dis:1:1:7": "BDR"})}, document=doc), self.V)

    def test_value_outside_vocabulary_refuses(self):
        r = rules(rules_=[{"name": "x", "nation": "ZZZ", "match": {"country": [1]}}])
        with self.assertRaises(m.Refusal):
            m.translate(src(ingest={"edge-a": r}), self.V)

    def test_sim_order_is_edge_default_then_document_then_site_nation(self):
        sim = {"edge_defaults": {"edge-a": "ATL"}, "document_default": "BDR",
               "site_nation": "ATL", "sites": {}}
        out = m.translate(src(edges=["edge-a", "edge-b"], sim=sim), self.V)
        got = {d["scope"]["id"]: (d["labels"]["originator_nation"], d["replaces"])
               for d in out["declarations"]}
        self.assertEqual(got["edge-a"][0], "ATL")
        self.assertEqual(got["edge-b"], ("BDR", "sim document default for edge-b"))
        self.assertTrue(all(d["scope"]["records"] == ["logistics"] for d in out["declarations"]))

    def test_spares_scope_is_the_logistics_site_and_root_door(self):
        sim = {"edge_defaults": {}, "document_default": None, "site_nation": "",
               "sites": {"s1": "BDR", "s2": ""}}
        (d,) = m.translate(src(sim=sim), self.V)["declarations"]
        self.assertEqual(d["scope"], {"kind": "logistics-site", "id": "s1", "records": ["spares"]})
        self.assertIsNone(d["door_edge"])

    def test_edge_default_for_an_edge_nobody_runs_is_owed_not_written(self):
        sim = {"edge_defaults": {"edge-z": "ATL"}, "document_default": None,
               "site_nation": "", "sites": {}}
        out = m.translate(src(sim=sim), self.V)
        self.assertEqual(out["declarations"], [])
        self.assertIn("edge-z", out["owed"][0]["what"])

    def test_undated_file_row_is_owed(self):
        doc = {"assets": {"dis:1:1:7": {"originator_nation": "ATL"},
                          "dis:1:1:8": {"originator_nation": "ATL",
                                        "declared_by": "o", "declared_at": "2026-11-06"}}}
        owed = m.translate(src(document=doc), self.V)["owed"]
        self.assertEqual([o["what"] for o in owed], ["file row dis:1:1:7"])

    def test_mapper_document_default_becomes_entity_site_per_edge(self):
        out = m.translate(src(edges=["edge-a", "edge-b"],
                              document={"default_originator_nation": "ATL"}), self.V)
        self.assertEqual([(d["scope"]["id"], d["scope"]["records"]) for d in out["declarations"]],
                         [("edge-a", ["entity"]), ("edge-b", ["entity"])])


class Overlap(unittest.TestCase):
    def test_boxes(self):
        self.assertTrue(m.boxes_overlap(BOX_A, BOX_B))
        self.assertFalse(m.boxes_overlap(BOX_A, BOX_FAR))

    def test_antimeridian_box(self):
        wrap = {"south": 0, "west": 170, "north": 10, "east": -170}
        self.assertTrue(m.boxes_overlap(wrap, {"south": 5, "west": 175, "north": 6, "east": 176}))
        self.assertTrue(m.boxes_overlap(wrap, {"south": 5, "west": -175, "north": 6, "east": -174}))
        self.assertFalse(m.boxes_overlap(wrap, {"south": 5, "west": 0, "north": 6, "east": 10}))

    def test_marking_and_mixed_kinds_are_undecidable(self):
        self.assertIsNone(m.matches_overlap({"marking": "^A"}, {"marking": "^B"}))
        self.assertIsNone(m.matches_overlap({"geofence": BOX_A}, {"country": [1]}))
        self.assertFalse(m.matches_overlap({"country": [1]}, {"country": [2]}))

    def _rule(self, nation, match, edge="edge-a"):
        return {"kind": "rule", "scope": {"kind": "edge", "id": edge, "records": ["entity"]},
                "match": match, "labels": {"originator_nation": nation, "releasable_to": []},
                "replaces": f"{nation} {json.dumps(match)} {edge}"}

    def test_overlapping_rules_with_different_nations_conflict(self):
        c = m.find_conflicts([self._rule("ATL", {"geofence": BOX_A}),
                              self._rule("BDR", {"geofence": BOX_B})])
        self.assertEqual(len(c), 1)
        self.assertTrue(c[0]["decided"])

    def test_disjoint_or_agreeing_or_other_edge_do_not_conflict(self):
        self.assertEqual(m.find_conflicts([self._rule("ATL", {"geofence": BOX_A}),
                                           self._rule("BDR", {"geofence": BOX_FAR})]), [])
        self.assertEqual(m.find_conflicts([self._rule("ATL", {"geofence": BOX_A}),
                                           self._rule("ATL", {"geofence": BOX_B})]), [])
        self.assertEqual(m.find_conflicts([self._rule("ATL", {"geofence": BOX_A}),
                                           self._rule("BDR", {"geofence": BOX_B}, "edge-b")]), [])

    def test_marking_against_a_different_nation_conflicts_undecided(self):
        c = m.find_conflicts([self._rule("ATL", {"marking": "^A"}),
                              self._rule("BDR", {"country": [3]})])
        self.assertEqual(len(c), 1)
        self.assertFalse(c[0]["decided"])

    def test_entity_site_conflicts_with_a_rule_of_another_nation(self):
        site = m._site("edge", "edge-a", ["entity"], "BDR", "doc default", "edge-a")
        self.assertEqual(len(m.find_conflicts([site, self._rule("ATL", {"country": [1]})])), 1)

    def test_different_record_classes_do_not_conflict(self):
        logi = m._site("edge", "edge-a", ["logistics"], "BDR", "sim default", "edge-a")
        self.assertEqual(m.find_conflicts([logi, self._rule("ATL", {"country": [1]})]), [])


class Census(unittest.TestCase):
    def test_rows_parse_nulls_and_dedupe(self):
        tsv = "a\tATL\t{}\na\tATL\t{}\nb\t\\N\t\\N\n"
        self.assertEqual(m.census_rows(tsv), [["a", "ATL", "{}"], ["b", None, None]])

    def test_malformed_row_refuses(self):
        with self.assertRaises(m.Refusal):
            m.census_rows("a\tATL\n")

    def test_equal_census_has_no_diff(self):
        c = {"pg-hq": {"t": [["a", "ATL", "{}"]]}}
        self.assertEqual(m.census_diff(c, json.loads(json.dumps(c))), [])

    def test_a_row_moving_to_unlabelled_is_one_removed_and_one_added(self):
        before = {"pg-hq": {"t": [["a", "ATL", "{}"]]}}
        after = {"pg-hq": {"t": [["a", None, None]]}}
        self.assertEqual([d["change"] for d in m.census_diff(before, after)], ["removed", "added"])

    def test_a_vanished_store_or_table_is_a_diff_not_a_match(self):
        before = {"pg-hq": {"t": []}, "pg-x": {"t": []}}
        self.assertEqual(len(m.census_diff(before, {"pg-hq": {"t": []}})), 1)
        self.assertEqual(len(m.census_diff({"pg-hq": {"t": []}}, {"pg-hq": {}})), 1)


class Prediction(unittest.TestCase):
    def _plan(self):
        return {"declarations": [{"door": "u1", "already_active": False},
                                 {"door": "u1", "already_active": True},
                                 {"door": "u2", "already_active": False}],
                "for_person": [{"asset_id": "dis:1:1:7", "originator_nation": "BDR",
                                "edge_id": "edge-a", "why": ""}],
                "owed": [], "needs_value_before_activation": {"entity": ["r1"], "refused": ["s1"]}}

    def test_counts_skip_already_active(self):
        p = m.build_prediction(self._plan(), "h1", "h2")
        self.assertEqual(p["load"]["declarations_to_post"], 2)
        self.assertEqual(p["load"]["already_active"], 1)
        self.assertEqual(p["load"]["by_door"], {"u1": 1, "u2": 1})
        self.assertIn("dis:1:1:7 moves to unlabelled", p["amend"]["if_not_declared"][0])
        self.assertIn("plan sha256: `h1`", m.prediction_md(p))

    def test_load_refuses_without_or_with_a_stale_prediction(self):
        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d)
            (out / "plan.json").write_text("{}", encoding="utf-8")
            (out / "census-before.json").write_text("{}", encoding="utf-8")
            with self.assertRaises(m.Refusal):
                m.check_prediction(out)
            pred = m.build_prediction({"declarations": [], "for_person": [], "owed": [],
                                       "needs_value_before_activation": m.needs_value([])},
                                      m.sha256_file(out / "plan.json"),
                                      m.sha256_file(out / "census-before.json"))
            (out / "prediction.json").write_text(json.dumps(pred), encoding="utf-8")
            m.check_prediction(out)
            (out / "plan.json").write_text('{"changed": 1}', encoding="utf-8")
            with self.assertRaises(m.Refusal):
                m.check_prediction(out)

    def test_canonical_ignores_owner_date_and_reason(self):
        a = {"kind": "site", "scope": {"kind": "edge", "id": "e", "records": ["entity"]},
             "labels": {"originator_nation": "ATL", "releasable_to": []}}
        b = dict(a, declared_by="x", declared_at="y", reason="z", replaces="w")
        self.assertEqual(m.canonical(a), m.canonical(b))


class Dims(unittest.TestCase):
    """DRAFT-SPEC-label-dims-site-and-census B5."""

    def _planned(self):
        s = src(ingest={"edge-a": rules(overrides={"dis:1:1:9": "exempt"},
                                        rules_=[{"name": "r", "nation": "ATL",
                                                 "match": {"geofence": BOX_A}}])},
                sim={"edge_defaults": {"edge-a": "ATL"}, "document_default": None,
                     "site_nation": None, "sites": {"depot-1": "BDR"}},
                document={"default_originator_nation": "BDR"})
        s["edges"] = ["edge-a"]
        return m.translate(s, ["ATL", "BDR"])["declarations"]

    def test_no_planned_declaration_has_dims(self):
        planned = self._planned()
        self.assertEqual(len(planned), 5)
        self.assertNotIn("dims", json.dumps(planned))
        self.assertNotIn("declared_under", json.dumps(planned))

    def test_the_list_is_every_site_and_rule_and_no_exemption(self):
        planned = self._planned()
        nv = m.needs_value(planned)
        self.assertEqual((len(nv["entity"]), len(nv["refused"])), (2, 2))
        self.assertEqual(sorted(nv["entity"] + nv["refused"]),
                         sorted(d["replaces"] for d in planned if d["kind"] != "exemption"))
        text = "\n".join(m.needs_value_lines(nv))
        for d in planned:
            (self.assertIn if d["kind"] != "exemption" else self.assertNotIn)(d["replaces"], text)

    def test_the_prediction_prints_the_list(self):
        plan = {"declarations": [], "for_person": [], "owed": [],
                "needs_value_before_activation": {"entity": ["rule-1"], "refused": ["spares-1"]}}
        md = m.prediction_md(m.build_prediction(plan, "h1", "h2"))
        self.assertIn("rule-1", md)
        self.assertIn("spares-1", md)

    class _Kube:
        def __init__(self, held, rows):
            self.held, self.rows = held, rows

        def psql(self, pod, sql):
            return ("t" if self.held else "f") if "to_regclass" in sql else self.rows

    def test_plan_refuses_under_an_active_second_dimension_and_names_it(self):
        with self.assertRaises(m.Refusal) as r:
            m.require_nation_only(self._Kube(True, "pol:2\tdata_rights_holder\n"), ["pg-0"])
        self.assertIn("pol:2", r.exception.reason)
        self.assertIn("data_rights_holder", r.exception.reason)

    def test_a_nation_only_policy_or_none_active_goes_on(self):
        m.require_nation_only(self._Kube(True, "pol:1\t\n"), ["pg-0"])
        m.require_nation_only(self._Kube(True, ""), ["pg-0"])

    def test_a_store_without_the_held_table_is_refused_not_read_as_nation_only(self):
        with self.assertRaises(m.Refusal):
            m.require_nation_only(self._Kube(False, ""), ["pg-0"])

    def test_one_superseded_with_dims_is_still_found_as_loaded(self):
        planned = self._planned()[1]
        held = dict(planned, labels=dict(planned["labels"], dims={"data_rights_holder": ["H1"]}),
                    status="active")
        self.assertEqual(m.canonical(planned), m.canonical(held))
        other = dict(planned, labels=dict(planned["labels"], originator_nation="BDR"))
        self.assertNotEqual(m.canonical(planned), m.canonical(other))


class Route(unittest.TestCase):
    def _d(self, edge):
        return {"kind": "site", "scope": {"kind": "edge", "id": edge or "s", "records": ["x"]},
                "labels": {}, "replaces": f"r {edge}", "door_edge": edge}

    def test_routes_by_the_peps_own_answers_and_marks_active(self):
        active = dict(self._d("edge-a"), status="active")
        peps = {"u1": {"edges": ["edge-a"], "declarations": [active]},
                "u0": {"root": True, "edges": []}}
        ds = [self._d("edge-a"), self._d(None)]
        m.route(ds, peps)
        self.assertEqual([(d["door"], d["already_active"]) for d in ds],
                         [("u1", True), ("u0", False)])

    def test_unserved_or_doubly_served_edge_refuses(self):
        with self.assertRaises(m.Refusal):
            m.route([self._d("edge-b")], {"u1": {"edges": ["edge-a"]}})
        with self.assertRaises(m.Refusal):
            m.route([], {"u1": {"edges": ["edge-a"]}, "u2": {"edges": ["edge-a"]}})


class Withheld(unittest.TestCase):
    """DRAFT-SPEC-label-dims-site-and-census C6: a declaration the PEP hides from
    the session's subject must halt the run, not be posted again."""
    STORE = "x-tier-pg-a-0"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = pathlib.Path(tmp.name)
        self.nations, self.holds, self.key_filter = {"ATL", "BDR"}, {"H1"}, True
        self.tier, self.running, self.posts = "region-a", [self.STORE], []
        self.boxes, self.fail, self.stored = [BOX_A], {}, True
        self.rows = [self._row("sd:one", "ATL"), self._row("sd:two", "BDR"),
                     self._row("sd:three", "ATL", holder="H1"),
                     self._row("sd:four", "ATL", status="withdrawn"),
                     self._row("sd:five", "CRD", tier="region-b")]
        test = self

        class Kube:
            def __init__(self, context, namespace):
                pass

            def pods(self):
                return {"items": [pod(n, {}) for n in test.running]
                        + [pod("ingest", {"OPENDDIL_EDGE_ID": "edge-a",
                                          "DIS_NATION_RULES": rules(rules_=[
                                              {"name": f"r{i}", "nation": "ATL", "match": {"geofence": b}}
                                              for i, b in enumerate(test.boxes)])})]}

            def psql(self, pod_, sql):
                if sql == m.ACTIVE_IDS:
                    return "".join(f"{r['tier']}\t{r['id']}\n" for r in test.rows if r["status"] == "active")
                return "t\n" if "to_regclass" in sql else ""

        class Pep:
            def __init__(self, url, session_file, ca):
                pass

            def describe(self):
                return {"owning_tier": test.tier, "root": True, "edges": ["edge-a"],
                        "declarations": [dict(r.get("stated", {}), declaration_id=r["id"], status=r["status"])
                                         for r in test.rows if r["tier"] == test.tier and test._sees(r)]}

            def post(self, decl):
                return test._post(decl)

        for name, stand_in in (("Kube", Kube), ("Pep", Pep), ("run_guard", lambda d: "ctx")):
            p = mock.patch.object(m, name, stand_in)
            p.start()
            self.addCleanup(p.stop)

    def _post(self, decl):
        """The answer shapes of the PEP's POST /declarations/site (openddil-demo).
        self.fail: post number -> an exception to raise or an answer to give."""
        self.posts.append(decl["replaces"])
        got = self.fail.get(len(self.posts))
        if isinstance(got, Exception):
            raise got
        if got is not None:
            return got
        self._store(decl, f"sd:new{len(self.posts)}")
        return 201, {"declared": {"declaration_id": f"sd:new{len(self.posts)}"},
                     "superseded": None, "reference": "REF1"}

    def _store(self, decl, id_):
        if self.stored:
            self.rows.append(dict(self._row(id_, "ATL"), stated={
                k: decl[k] for k in ("kind", "scope", "match", "labels")}))

    def _log(self):
        (p,) = self.out.glob("load-log-*.json")
        log = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual(p.name, f"load-log-{m.sha256_file(self.out / 'plan.json')}.json")
        return p, log

    @staticmethod
    def _row(id_, nation, holder=None, status="active", tier="region-a"):
        return {"id": id_, "nation": nation, "holder": holder, "status": status, "tier": tier}

    def _sees(self, r):
        return r["nation"] in self.nations and (
            not self.key_filter or r["holder"] is None or r["holder"] in self.holds)

    def _run(self, step):
        argv = [step, "--out", str(self.out)]
        if step != "predict":
            argv += ["--helm-dir", "h", "-n", "ns", "--pep", "http://p", "--session", "s"]
        if step == "plan":
            argv += ["--vocabulary", "ATL,BDR"]
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            return m.main(argv), err.getvalue()

    def _refused(self, step, count):
        code, err = self._run(step)
        self.assertEqual(code, m.EXIT_REFUSED)
        self.assertIn(f"declarations_withheld_from_subject: tier region-a: {count}\n", err)
        self.assertNotIn("sd:", err)
        self.assertEqual(self.posts, [])

    def test_none_withheld_goes_on_to_the_post(self):
        for step in ("plan", "predict", "load"):
            self.assertEqual(self._run(step), (m.EXIT_OK, ""))
        self.assertEqual(len(self.posts), 1)

    def test_one_withheld_by_nation_refuses_with_the_key_filter_off(self):
        self.key_filter, self.nations = False, {"ATL"}
        self._refused("plan", 1)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_one_withheld_by_the_key_filter_refuses(self):
        self.holds = set()
        self._refused("plan", 1)
        self.key_filter = False  # the same subject, with the filter off
        self.assertEqual(self._run("plan")[0], m.EXIT_OK)

    def test_one_withheld_between_plan_and_load_refuses_before_the_first_post(self):
        self._run("plan"), self._run("predict")
        self.holds = set()
        self._refused("load", 1)

    def test_a_store_that_stopped_between_plan_and_load_refuses(self):
        self._run("plan"), self._run("predict")
        self.running = ["x-tier-pg-b-0"]
        code, err = self._run("load")
        self.assertEqual((code, self.posts), (m.EXIT_REFUSED, []))
        self.assertIn(self.STORE, err)

    def test_a_declaration_posted_between_plan_and_load_refuses(self):
        self._run("plan"), self._run("predict")
        self._store(json.loads((self.out / "plan.json").read_text())["declarations"][0], "sd:by-hand")
        code, err = self._run("load")
        self.assertEqual((code, self.posts), (m.EXIT_REFUSED, []))
        self.assertIn("plan_out_of_date", err)
        self.assertEqual(list(self.out.glob("load-log-*")), [])
        for step in ("plan", "predict", "load"):
            self.assertEqual(self._run(step), (m.EXIT_OK, ""))
        self.assertEqual(self.posts, [])

    def test_one_withdrawn_between_plan_and_load_refuses_and_is_not_skipped(self):
        for step in ("plan", "predict", "load", "plan", "predict"):
            self.assertEqual(self._run(step), (m.EXIT_OK, ""))
        self.rows[-1]["status"] = "withdrawn"
        code, err = self._run("load")
        self.assertEqual((code, len(self.posts)), (m.EXIT_REFUSED, 1))
        self.assertIn("plan_out_of_date", err)

    def test_a_second_load_on_one_plan_refuses(self):
        for step in ("plan", "predict", "load"):
            self.assertEqual(self._run(step), (m.EXIT_OK, ""))
        _, log = self._log()
        self.assertEqual([(x["declaration_id"], x["reference"]) for x in log["loaded"]], [("sd:new1", "REF1")])
        self.rows.pop()  # not stored yet: only the log knows
        code, err = self._run("load")
        self.assertEqual((code, len(self.posts)), (m.EXIT_REFUSED, 1))
        self.assertIn("plan_already_loaded", err)

    def test_a_first_post_refused_by_the_door_may_be_loaded_again(self):
        self.fail = {1: (422, {"error": "site declaration refused", "cause": "c", "reference": "R"})}
        self._run("plan"), self._run("predict")
        self.assertEqual(self._run("load")[0], m.EXIT_REFUSED)
        _, log = self._log()
        self.assertEqual((log["refused"]["status"], log["refused"]["reason"], log["refused"]["reference"],
                          log["unknown"], log["loaded"]), (422, "c", "R", [], []))
        self.assertEqual(self._run("load"), (m.EXIT_OK, ""))

    def test_a_connection_lost_on_the_second_of_three_posts(self):
        self.boxes = [BOX_A, BOX_FAR, {"south": 40, "west": 40, "north": 50, "east": 50}]
        self.fail = {2: ConnectionResetError()}
        self._run("plan"), self._run("predict")
        code, err = self._run("load")
        self.assertEqual((code, len(self.posts)), (m.EXIT_REFUSED, 2))
        self.assertIn("no answer (ConnectionResetError)", err)
        path, log = self._log()
        self.assertEqual([len(log[k]) for k in ("loaded", "unknown", "not_attempted")], [1, 1, 1])
        self.assertIn("plan_already_loaded", self._run("load")[1])
        self.assertIn("load_post_unknown", self._run("plan")[1])
        log["unknown"] = []  # a person found that it was not stored
        path.write_text(json.dumps(log), encoding="utf-8")
        self.fail = {}
        for step in ("plan", "predict", "load"):
            self.assertEqual(self._run(step), (m.EXIT_OK, ""))
        self.assertEqual(self.posts[2:], self.posts[1:2] + log["not_attempted"])
        self.assertEqual(len(list(self.out.glob("load-log-*.json"))), 2)

    def test_a_run_that_dies_in_a_post_leaves_it_as_unknown(self):
        self._run("plan"), self._run("predict")
        with mock.patch.object(self, "_post", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self._run("load")
        self.assertEqual(len(self._log()[1]["unknown"]), 1)
        self.assertIn("plan_already_loaded", self._run("load")[1])

    def test_an_answer_that_does_not_settle_it_is_unknown(self):
        for got in ((502, {"cause": "declaration intake unreachable: TimeoutError"}), (201, {}), (302, {})):
            with self.subTest(got[0]):
                for p in self.out.iterdir():
                    p.unlink()
                self.posts, self.fail = [], {1: got}
                self._run("plan"), self._run("predict")
                self.assertEqual(self._run("load")[0], m.EXIT_REFUSED)
                self.assertEqual(len(self._log()[1]["unknown"]), 1)

    def test_a_new_plan_waits_for_the_loaded_id_to_appear(self):
        self.stored = False
        for step in ("plan", "predict", "load"):
            self.assertEqual(self._run(step), (m.EXIT_OK, ""))
        before = (self.out / "plan.json").read_bytes()
        code, err = self._run("plan")
        self.assertEqual(code, m.EXIT_REFUSED)
        self.assertIn("loaded_not_yet_visible", err)
        self.assertEqual((self.out / "plan.json").read_bytes(), before)
        for status in ("active", "withdrawn"):
            self.rows = [self._row("sd:new1", "ATL", status=status)]
            self.assertEqual(self._run("plan"), (m.EXIT_OK, ""))

    def test_a_log_that_does_not_read_refuses_both_steps(self):
        self._run("plan"), self._run("predict")
        (self.out / "load-log-x.json").write_text("{", encoding="utf-8")
        for step in ("plan", "load"):
            code, err = self._run(step)
            self.assertEqual((code, self.posts), (m.EXIT_REFUSED, []))
            self.assertIn("load-log-x.json", err)

    def test_a_door_with_no_pep_refuses_before_the_first_post(self):
        self._run("plan"), self._run("predict")
        p = self.out / "plan.json"
        p.write_text(p.read_text(encoding="utf-8").replace("http://p", "http://q"), encoding="utf-8")
        self._run("predict")
        code, err = self._run("load")
        self.assertEqual((code, self.posts), (m.EXIT_REFUSED, []))
        self.assertIn("no --pep on this run for: http://q", err)

    def test_an_answer_with_no_owning_tier_refuses(self):
        self.tier = None
        self.assertEqual(self._run("plan")[0], m.EXIT_REFUSED)

    def test_every_tier_short_is_named_and_the_stores_are_taken_together(self):
        class Kube:
            def psql(self, pod_, sql):
                return {"a": "t1\tx\nt2\ty\n", "b": "t1\tz\n"}[pod_]
        with self.assertRaises(m.Refusal) as r:
            m.require_all_visible(Kube(), ["a", "b"], {"u1": {"owning_tier": "t1"}, "u2": {"owning_tier": "t2"}})
        self.assertEqual(r.exception.reason, "declarations_withheld_from_subject: tier t1: 2, tier t2: 1")


class SessionFile(unittest.TestCase):
    def test_first_non_empty_line_only(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "s"
            p.write_text("\n  sid=abc  \nsecond-line\n", encoding="utf-8")
            self.assertEqual(m.first_line(p), "sid=abc")


if __name__ == "__main__":
    unittest.main()
