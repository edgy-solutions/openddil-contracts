"""
test_evidence_index.py — decisions/EVIDENCE-INDEX.md (ADR-0037, gap VE-1) is generated where it can be,
and checked for shape where it cannot.

scripts/evidence-index.py regenerates the finding-document table and checks the hand table's rows;
the decision-indexes workflow runs it as a step of its own, and scripts/check-decision-indexes.sh never
runs it. Hermetic: temp copies of decisions/ and scripts/,
the script run as a subprocess. No row is checked for truth, and these tests do not pretend otherwise.

The bash used is OPENDDIL_BASH if set, else the first `bash` on PATH.
"""
import os
import pathlib
import shutil
import subprocess
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "evidence-index.py"
INDEX = ROOT / "scripts" / "check-decision-indexes.sh"
WF = ROOT / ".github" / "workflows" / "decision-indexes.yml"
BASH = os.environ.get("OPENDDIL_BASH") or shutil.which("bash")
HAND_END = "<!-- evidence-index:hand:end -->"
FLEET_END = "<!-- evidence-index:fleet:end -->"
GOOD = "| EV-01 | test run | the thing ran | 2026-11-01 | abc1234 | not stated | `openddil-helm:tests/x.sh` |"


def tree(tmp_path):
    shutil.copytree(ROOT / "decisions", tmp_path / "decisions")
    shutil.copytree(ROOT / "scripts", tmp_path / "scripts")
    (tmp_path / ".github").mkdir()
    shutil.copy(ROOT / ".github" / "invincible-agent.ref", tmp_path / ".github" / "invincible-agent.ref")
    return tmp_path


def run(root, *args):
    return subprocess.run([sys.executable, "-B", str(root / "scripts" / "evidence-index.py"),
                           "--root", str(root), *args], capture_output=True, text=True)


def idx(root):
    return root / "decisions" / "EVIDENCE-INDEX.md"


def add_rows(root, *rows):
    p = idx(root)
    p.write_text(p.read_text(encoding="utf-8").replace(HAND_END, "\n".join(rows) + "\n" + HAND_END),
                 encoding="utf-8")


def add_fleet(root, *rows):
    p = idx(root)
    p.write_text(p.read_text(encoding="utf-8").replace(FLEET_END, "\n".join(rows) + "\n" + FLEET_END),
                 encoding="utf-8")


def ev(n, form="executed procedure", site="not stated"):
    return f"| EV-{n:02d} | {form} | w | 2026-11-01 | abc1234 | {site} | `openddil-helm:a` |"


def fc(i="FC-01", claim="all sites run it", sites="edge-a, edge-b", rests="EV-07, EV-08"):
    return f"| {i} | {claim} | {sites} | {rests} |"


def two_sites(t):
    add_rows(t, ev(7, site="edge-a"), ev(8, site="edge-b"))


def doc(root, name, body):
    (root / "decisions" / name).write_text(body, encoding="utf-8")


def row_for(root, stem):
    return next(l for l in idx(root).read_text(encoding="utf-8").splitlines() if l.startswith(f"| {stem} |"))


def test_the_real_tree_passes_check():
    r = subprocess.run([sys.executable, "-B", str(SCRIPT), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    assert "27 generated row(s)" in r.stdout
    assert "0 fleet row(s)" in r.stdout


def test_the_real_tree_passes_the_index_script_and_the_evidence_check():
    r = subprocess.run([BASH, str(INDEX)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "evidence index" not in r.stdout
    r = run(ROOT, "--check")
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.startswith("evidence index clean:")


def test_a_new_finding_document_without_regeneration_fails_and_the_diff_names_it(tmp_path):
    t = tree(tmp_path)
    doc(t, "AUDIT-2099-01-01-x.md", "# Audit x\n")
    r = run(t, "--check")
    assert r.returncode == 1
    assert "AUDIT-2099-01-01-x" in r.stdout
    assert "run: python3 scripts/evidence-index.py --write" in r.stdout


def test_write_repairs_and_is_byte_stable(tmp_path):
    t = tree(tmp_path)
    doc(t, "AUDIT-2099-01-01-x.md", "# Audit x\n")
    assert run(t, "--write").returncode == 0
    assert run(t, "--check").returncode == 0
    first = idx(t).read_bytes()
    assert run(t, "--write").returncode == 0
    assert idx(t).read_bytes() == first
    assert b"AUDIT-2099-01-01-x" in first


def test_write_touches_nothing_outside_the_markers(tmp_path):
    t = tree(tmp_path)
    add_rows(t, GOOD)
    before = idx(t).read_text(encoding="utf-8")
    doc(t, "DESIGN-2099-01-01-y.md", "# Design y\n")
    run(t, "--write")
    after = idx(t).read_text(encoding="utf-8")
    cut = lambda s: (s.split("generated:begin -->")[0], s.split("generated:end -->")[1])
    assert cut(before) == cut(after)


def test_a_generated_row_deleted_by_hand_fails(tmp_path):
    t = tree(tmp_path)
    lines = idx(t).read_text(encoding="utf-8").splitlines(keepends=True)
    drop = next(i for i, l in enumerate(lines) if l.startswith("| AUDIT-2026-08-07"))
    del lines[drop]
    idx(t).write_text("".join(lines), encoding="utf-8")
    r = run(t, "--check")
    assert r.returncode == 1
    assert "AUDIT-2026-08-07" in r.stdout


def test_an_anchor_line_gives_stated_and_none_gives_not_stated(tmp_path):
    t = tree(tmp_path)
    doc(t, "AUDIT-2099-01-01-a.md", "# With\n\n**Anchor:** abc1234\n")
    doc(t, "AUDIT-2099-01-02-b.md", "# Dotted\n\nx · **Anchor:** abc1234\n")
    doc(t, "AUDIT-2099-01-03-c.md", "# Without\n\nAnchor: not bold\n")
    run(t, "--write")
    assert "| stated in the document |" in row_for(t, "AUDIT-2099-01-01-a")
    assert "| stated in the document |" in row_for(t, "AUDIT-2099-01-02-b")
    assert "| not stated |" in row_for(t, "AUDIT-2099-01-03-c")


def test_a_pipe_in_a_title_is_escaped(tmp_path):
    t = tree(tmp_path)
    doc(t, "AUDIT-2099-01-01-p.md", "# a | b\n")
    run(t, "--write")
    assert "| a \\| b |" in row_for(t, "AUDIT-2099-01-01-p")
    assert run(t, "--check").returncode == 0


BAD = {
    "bad ID": ("| EV-1 | test run | w | 2026-11-01 | abc1234 | not stated | `openddil-helm:a` |", "ID"),
    "bad form": ("| EV-01 | vibes | w | 2026-11-01 | abc1234 | not stated | `openddil-helm:a` |", "Form"),
    "bad date": ("| EV-01 | test run | w | 2026-1-01 | abc1234 | not stated | `openddil-helm:a` |", "When"),
    "bad version": ("| EV-01 | test run | w | 2026-11-01 | v1 | not stated | `openddil-helm:a` |", "Version"),
    "unknown repo": ("| EV-01 | test run | w | 2026-11-01 | abc1234 | not stated | `openddil-nope:a` |", "Where"),
    "missing link": ("| EV-01 | test run | w | 2026-11-01 | abc1234 | not stated | [x](NOPE.md) |", "does not exist"),
    "long what": (f"| EV-01 | test run | {'w' * 201} | 2026-11-01 | abc1234 | not stated | `openddil-helm:a` |", "201 characters"),
    "cell count": ("| EV-01 | test run | w | 2026-11-01 | abc1234 | not stated |", "6 cells"),
}


@pytest.mark.parametrize("name", sorted(BAD))
def test_each_hand_row_rule_refuses_its_defect(tmp_path, name):
    row, needle = BAD[name]
    t = tree(tmp_path)
    add_rows(t, row)
    r = run(t, "--check")
    assert r.returncode == 1
    assert needle in r.stdout


def test_a_duplicate_id_is_refused(tmp_path):
    t = tree(tmp_path)
    add_rows(t, GOOD, GOOD)
    r = run(t, "--check")
    assert r.returncode == 1
    assert "duplicated" in r.stdout


def test_two_bad_rows_are_both_reported(tmp_path):
    t = tree(tmp_path)
    add_rows(t, BAD["bad date"][0], BAD["bad version"][0].replace("EV-01", "EV-02"))
    r = run(t, "--check")
    assert r.returncode == 1
    assert "When" in r.stdout and "Version" in r.stdout


def test_a_good_hand_row_of_each_form_passes(tmp_path):
    t = tree(tmp_path)
    add_rows(
        t,
        "| EV-11 | finding document | a | 2026-11-01 | abc1234 | not stated | `openddil-contracts:decisions/x.md` |",
        "| EV-12 | executed procedure | b | 2026-11-02 | chart 1.2.3 | not stated | `openddil-helm:docs/p.md` |",
        "| EV-013 | test run | c | 2026-11-03 | not stated | not stated | [R](README.md) |",
        "| EV-14 | measured pair | d | 2026-11-04 | " + "a" * 40 + " | not stated | `openddil-stack:m` |",
    )
    r = run(t, "--check")
    assert r.returncode == 0, r.stdout
    assert "10 hand row(s)" in r.stdout


@pytest.mark.parametrize("marker", ["<!-- evidence-index:generated:begin -->", HAND_END])
def test_a_missing_marker_fails(tmp_path, marker):
    t = tree(tmp_path)
    p = idx(t)
    p.write_text(p.read_text(encoding="utf-8").replace(marker + "\n", ""), encoding="utf-8")
    r = run(t, "--check")
    assert r.returncode == 1
    assert "markers" in r.stdout


def test_a_duplicated_marker_fails(tmp_path):
    t = tree(tmp_path)
    add_rows(t, HAND_END)
    assert run(t, "--check").returncode == 1


def _stale(t):
    """Add a finding document the README lists and the evidence index does not."""
    doc(t, "AUDIT-2099-01-01-x.md", "# Audit x\n")
    readme = t / "decisions" / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8") + "\n- [AUDIT-2099-01-01-x.md](AUDIT-2099-01-01-x.md)\n",
                      encoding="utf-8")


def test_a_stale_index_fails_the_check_and_a_rewrite_clears_it(tmp_path):
    t = tree(tmp_path)
    _stale(t)
    r = run(t, "--check")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "evidence-index.py --write" in r.stdout
    assert run(t, "--write").returncode == 0
    assert run(t, "--check").returncode == 0


def test_the_index_script_neither_runs_nor_names_the_evidence_index(tmp_path):
    """The export kit carries its own copy of the index script, and a test there compares the two
    outputs line for line. So the evidence index must not change what the index script prints or
    returns: a stale evidence index is the other check's finding."""
    text = INDEX.read_text(encoding="utf-8").lower()
    assert "evidence-index" not in text and "evidence index" not in text
    t = tree(tmp_path)
    _stale(t)
    assert run(t, "--check").returncode == 1
    r = subprocess.run([BASH, str(t / "scripts" / "check-decision-indexes.sh")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "evidence index" not in (r.stdout + r.stderr).lower()


def _wf():
    return yaml.safe_load(WF.read_text(encoding="utf-8"))


def test_the_workflow_path_lists_name_both_new_files_and_the_pytest_step_runs_the_test():
    on = _wf()[True]
    for event in ("push", "pull_request"):
        for p in ("scripts/evidence-index.py", "tests/test_evidence_index.py"):
            assert p in on[event]["paths"], (event, p)
    steps = _wf()["jobs"]["check"]["steps"]
    pytest_runs = [s["run"] for s in steps if "pytest -q" in s.get("run", "")]
    assert any("tests/test_evidence_index.py" in r and "tests/test_iagent_citation_pins.py" in r
               for r in pytest_runs)


def test_the_workflow_checks_the_evidence_index_in_one_step_of_its_own():
    steps = _wf()["jobs"]["check"]["steps"]
    mine = [s for s in steps if "evidence-index.py" in s.get("run", "")]
    assert len(mine) == 1, mine
    assert mine[0]["run"].strip() == "python3 scripts/evidence-index.py --check"
    assert "if" not in mine[0] and "continue-on-error" not in mine[0]
    index_step = next(s for s in steps if "check-decision-indexes.sh" in s.get("run", ""))
    assert "evidence" not in index_step["run"]


# ---- the Site column and the fleet-claims table (ADR-0037 VE-5) ----

def test_a_fleet_claim_over_two_sites_with_one_record_fails_and_names_the_missing_site(tmp_path):
    t = tree(tmp_path)
    add_rows(t, ev(7, site="edge-a"), ev(8, site="edge-a"))
    add_fleet(t, fc())
    r = run(t, "--check")
    assert r.returncode == 1, r.stdout
    assert "FC-01: site edge-b has no record of its own among EV-07, EV-08" in r.stdout


def test_a_fleet_claim_over_two_sites_each_with_its_own_record_passes(tmp_path):
    t = tree(tmp_path)
    two_sites(t)
    add_fleet(t, fc())
    r = run(t, "--check")
    assert r.returncode == 0, r.stdout
    assert "1 fleet row(s)" in r.stdout


def test_a_fleet_claim_whose_only_record_for_a_site_is_not_stated_fails(tmp_path):
    t = tree(tmp_path)
    add_rows(t, ev(7, site="edge-a"), ev(8, site="not stated"))
    add_fleet(t, fc())
    r = run(t, "--check")
    assert r.returncode == 1
    assert "FC-01: site edge-b has no record" in r.stdout


def test_one_sites_record_listed_for_another_site_fails(tmp_path):
    t = tree(tmp_path)
    add_rows(t, ev(7, site="edge-a"))
    add_fleet(t, fc(sites="edge-b", rests="EV-07"))
    r = run(t, "--check")
    assert r.returncode == 1
    assert "FC-01: site edge-b has no record of its own among EV-07" in r.stdout


def test_a_record_for_a_site_outside_rests_on_does_not_count(tmp_path):
    t = tree(tmp_path)
    two_sites(t)
    add_fleet(t, fc(rests="EV-07"))
    r = run(t, "--check")
    assert r.returncode == 1
    assert "site edge-b" in r.stdout


def test_every_failing_site_is_reported(tmp_path):
    t = tree(tmp_path)
    add_rows(t, ev(7))
    add_fleet(t, fc(sites="edge-a, edge-b", rests="EV-07"))
    r = run(t, "--check")
    assert "site edge-a" in r.stdout and "site edge-b" in r.stdout


SITE_BAD = {
    "uppercase": (ev(90, site="Edge-A"), "Site"),
    "leading digit": (ev(90, site="1edge"), "Site"),
    "too long": (ev(90, site="a" * 64), "Site"),
    "empty": (ev(90, site=""), "Site"),
    "n/a on executed procedure": (ev(90, "executed procedure", "n/a"), "'n/a' is allowed only"),
    "n/a on measured pair": (ev(90, "measured pair", "n/a"), "'n/a' is allowed only"),
}


@pytest.mark.parametrize("name", sorted(SITE_BAD))
def test_each_site_rule_refuses_its_defect(tmp_path, name):
    row, needle = SITE_BAD[name]
    t = tree(tmp_path)
    add_rows(t, row)
    r = run(t, "--check")
    assert r.returncode == 1
    assert needle in r.stdout


@pytest.mark.parametrize("form,site", [
    ("finding document", "n/a"), ("test run", "n/a"), ("finding document", "edge-a"),
    ("executed procedure", "edge-a"), ("executed procedure", "not stated"),
    ("measured pair", "a"), ("measured pair", "a" * 63), ("test run", "not stated"),
])
def test_each_site_rule_passes_its_allowed_value(tmp_path, form, site):
    t = tree(tmp_path)
    add_rows(t, ev(90, form, site))
    r = run(t, "--check")
    assert r.returncode == 0, r.stdout


FLEET_BAD = {
    "bad ID": (fc(i="FC-1"), "ID"),
    "empty sites": (fc(sites=""), "Sites is empty"),
    "duplicate site": (fc(sites="edge-a, edge-a", rests="EV-07"), "listed twice"),
    "bad site id": (fc(sites="Edge-A", rests="EV-07"), "not a site id"),
    "long claim": (fc(claim="c" * 201), "201 characters"),
    "empty claim": (fc(claim=""), "Claim is empty"),
    "empty rests on": (fc(rests=""), "Rests on is empty"),
    "unknown EV": (fc(rests="EV-07, EV-99"), "EV-99, which is not in the hand table"),
    "cell count": ("| FC-01 | c | edge-a |", "3 cells"),
}


@pytest.mark.parametrize("name", sorted(FLEET_BAD))
def test_each_fleet_shape_rule_refuses_its_defect(tmp_path, name):
    row, needle = FLEET_BAD[name]
    t = tree(tmp_path)
    two_sites(t)
    add_fleet(t, row)
    r = run(t, "--check")
    assert r.returncode == 1
    assert needle in r.stdout


def test_a_duplicate_fleet_id_is_refused(tmp_path):
    t = tree(tmp_path)
    two_sites(t)
    add_fleet(t, fc(), fc())
    r = run(t, "--check")
    assert r.returncode == 1
    assert "FC-01: ID FC-01 is duplicated" in r.stdout


@pytest.mark.parametrize("which", ["begin", "end"])
def test_a_missing_fleet_marker_fails(tmp_path, which):
    t = tree(tmp_path)
    p = idx(t)
    p.write_text(p.read_text(encoding="utf-8").replace(f"<!-- evidence-index:fleet:{which} -->\n", ""),
                 encoding="utf-8")
    r = run(t, "--check")
    assert r.returncode == 1
    assert "fleet markers" in r.stdout


def test_a_duplicated_fleet_marker_fails(tmp_path):
    t = tree(tmp_path)
    add_fleet(t, FLEET_END)
    r = run(t, "--check")
    assert r.returncode == 1
    assert "fleet markers" in r.stdout


def test_a_fleet_failure_and_a_hand_failure_are_both_reported(tmp_path):
    t = tree(tmp_path)
    add_rows(t, BAD["bad date"][0])
    add_fleet(t, fc(rests="EV-99"))
    r = run(t, "--check")
    assert "When" in r.stdout and "EV-99" in r.stdout


# ---- names, table heads, workflow path lists ----

def test_a_finding_name_with_the_kind_but_no_date_fails_and_is_named(tmp_path):
    t = tree(tmp_path)
    doc(t, "AUDIT-no-date.md", "# An audit\n")
    r = run(t, "--check")
    assert r.returncode != 0
    assert "AUDIT-no-date.md" in r.stdout and "YYYY-MM-DD" in r.stdout
    before = idx(t).read_text(encoding="utf-8")
    w = run(t, "--write")
    assert w.returncode != 0 and "AUDIT-no-date.md" in w.stdout
    assert idx(t).read_text(encoding="utf-8") == before


@pytest.mark.parametrize("name", ["audit-2026-01-31-topic.md", "Review-2026-01-31-topic.md"],
                         ids=["lower_case", "mixed_case"])
def test_a_finding_name_with_the_kind_not_in_upper_case_fails_and_is_named(tmp_path, name):
    t = tree(tmp_path)
    doc(t, name, "# A finding\n")
    r = run(t, "--check")
    assert r.returncode != 0
    assert name in r.stdout and "upper case" in r.stdout
    before = idx(t).read_text(encoding="utf-8")
    w = run(t, "--write")
    assert w.returncode != 0 and name in w.stdout
    assert idx(t).read_text(encoding="utf-8") == before


@pytest.mark.parametrize("name", ["AUDIT-2026-01-31-topic.md", "audit-no-date.md"],
                         ids=["dated", "lower_case_undated"])
def test_a_finding_document_in_a_subfolder_fails_and_is_named(tmp_path, name):
    t = tree(tmp_path)
    (t / "decisions" / "older").mkdir()
    doc(t, "older/" + name, "# A finding\n")
    r = run(t, "--check")
    assert r.returncode != 0
    assert "older/" + name in r.stdout and "subfolder" in r.stdout
    before = idx(t).read_text(encoding="utf-8")
    w = run(t, "--write")
    assert w.returncode != 0 and "older/" + name in w.stdout
    assert idx(t).read_text(encoding="utf-8") == before


def test_a_name_that_only_contains_a_kind_is_not_refused(tmp_path):
    t = tree(tmp_path)
    doc(t, "ADR-0040-audit.md", "# Not a finding document\n")
    assert run(t, "--check").returncode == 0


@pytest.mark.parametrize("name,reason", [
    ("AUDIT.md", "followed by a dash"),
    ("audit_x.md", "upper case"),
    ("REVIEW2026-01-01-x.md", "followed by a dash"),
    ("AUDIT-2026-01-01-x.MD", "extension must be .md"),
    ("BRIEF-2026-01-01-x.markdown", "extension must be .md"),
], ids=["no_dash_bare", "lower_underscore", "no_dash_digit", "upper_ext", "markdown_ext"])
def test_a_finding_shaped_name_the_index_would_skip_is_refused(tmp_path, name, reason):
    t = tree(tmp_path)
    doc(t, name, "# A finding\n")
    before = idx(t).read_text(encoding="utf-8")
    r = run(t, "--check")
    assert r.returncode != 0
    assert name in r.stdout and reason in r.stdout
    assert idx(t).read_text(encoding="utf-8") == before


@pytest.mark.parametrize("name", ["AUDITORS.md", "Reviewers-guide.md", "older/README.md"],
                         ids=["longer_word", "longer_word_mixed", "subfolder_not_finding"])
def test_a_name_that_is_not_finding_shaped_is_accepted(tmp_path, name):
    t = tree(tmp_path)
    (t / "decisions" / "older").mkdir()
    doc(t, name, "# Not a finding document\n")
    assert run(t, "--check").returncode == 0


def test_a_finding_shaped_name_two_folders_deep_is_refused(tmp_path):
    t = tree(tmp_path)
    (t / "decisions" / "a" / "b").mkdir(parents=True)
    doc(t, "a/b/REVIEW-2026-01-01-x.md", "# A review\n")
    r = run(t, "--check")
    assert r.returncode != 0
    assert "a/b/REVIEW-2026-01-01-x.md" in r.stdout and "subfolder" in r.stdout


def test_a_non_ascii_digit_date_in_a_finding_name_is_refused_not_indexed(tmp_path):
    t = tree(tmp_path)
    doc(t, "REVIEW-\u0662\u0660\u0662\u0666-12-01-foo.md", "# A review\n")
    r = run(t, "--check")
    assert r.returncode != 0
    assert "YYYY-MM-DD" in r.stdout


def _drop_first_row(root, begin):
    p = idx(root)
    lines = p.read_text(encoding="utf-8").split("\n")
    del lines[lines.index(begin) + 1]
    p.write_text("\n".join(lines), encoding="utf-8")


def test_a_hand_table_without_its_header_row_fails(tmp_path):
    t = tree(tmp_path)
    _drop_first_row(t, "<!-- evidence-index:hand:begin -->")
    r = run(t, "--check")
    assert r.returncode == 1
    assert "hand table: first row is not the header" in r.stdout
    assert "hand table: second row is not the separator" in r.stdout


def test_a_fleet_table_without_its_header_row_fails(tmp_path):
    t = tree(tmp_path)
    two_sites(t)
    add_fleet(t, fc())
    _drop_first_row(t, "<!-- evidence-index:fleet:begin -->")
    r = run(t, "--check")
    assert r.returncode == 1
    assert "fleet table: first row is not the header" in r.stdout


def test_a_table_with_fewer_than_two_lines_fails(tmp_path):
    t = tree(tmp_path)
    p = idx(t)
    lines = [l for l in p.read_text(encoding="utf-8").split("\n") if l != "|---|---|---|---|"]
    p.write_text("\n".join(lines), encoding="utf-8")
    r = run(t, "--check")
    assert r.returncode == 1
    assert "fleet table: fewer than two lines" in r.stdout


def test_the_workflow_push_and_pull_request_path_lists_are_equal():
    data = _wf()
    on = data.get("on", data.get(True))
    assert on["push"]["paths"] == on["pull_request"]["paths"]
    for event in ("push", "pull_request"):
        for p in ("scripts/evidence-index.py", "tests/test_evidence_index.py"):
            assert p in on[event]["paths"], (event, p)
