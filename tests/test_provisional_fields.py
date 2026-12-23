"""Tests for scripts/check_provisional_fields.py (no container, no port)."""
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "check_provisional_fields.py"

PROTO = '''
syntax = "proto3";
// message Fake { string decoy_line = 1; }
package demo.v1;

/* message Fake2 {
     string decoy_block = 1;
   } */
message Outer {
  string plain = 1;
  repeated string many = 2;
  map<string, int32> counts = 3;
  oneof choice {
    string left = 4;
    int32 right = 5;
  }
  message Inner {
    string nested_field = 1;
  }
  enum Kind { KIND_UNSPECIFIED = 0; }
  option deprecated = false;
}
message Other {
  string only_other = 1;
}
'''


def entry(message="demo.v1.Outer", field="plain", rec="ADR-0051",
          by="feat/x"):
    return (f"  - message: {message}\n    field: {field}\n"
            f"    binding_owed_by: {rec}\n    added_by: {by}\n")


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / "proto"
    root.mkdir()
    (root / "demo.proto").write_text(PROTO)
    return tmp_path, root


def run(tree, content, *flags):
    tmp, root = tree
    f = tmp / "pf.yaml"
    f.write_text(content)
    r = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), "--file", str(f),
         "--proto-root", str(root), *flags],
        capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def test_real_file_validates_and_release_passes():
    for flags in ([], ["--release"]):
        r = subprocess.run([sys.executable, "-I", str(SCRIPT), *flags],
                           capture_output=True, text=True, cwd="/")
        assert r.returncode == 0, r.stdout + r.stderr


def test_empty_list(tree):
    assert run(tree, "fields: []\n")[0] == 0
    code, out, _ = run(tree, "fields: []\n", "--release")
    assert code == 0 and "none listed" in out


def test_one_valid_entry(tree):
    content = "fields:\n" + entry(rec="ADR-0052", by="feat/branch-a")
    code, out, _ = run(tree, content)
    assert code == 0 and "1 listed" in out
    code, out, _ = run(tree, content, "--release")
    assert code == 1
    assert "demo.v1.Outer.plain" in out
    assert "ADR-0052" in out and "feat/branch-a" in out


@pytest.mark.parametrize("message,field", [
    ("demo.v1.Outer", "left"),
    ("demo.v1.Outer", "right"),
    ("demo.v1.Outer", "counts"),
    ("demo.v1.Outer", "many"),
    ("demo.v1.Outer.Inner", "nested_field"),
    ("demo.v1.Other", "only_other"),
])
def test_valid_field_kinds(tree, message, field):
    assert run(tree, "fields:\n" + entry(message, field))[0] == 0


def bad(tree, content, needle, *flags):
    code, _, err = run(tree, content, *flags)
    assert code == 2, err
    assert needle in err


def test_not_yaml(tree):
    bad(tree, "fields: [unclosed\n  - : :\n", "YAML")


def test_fields_not_list(tree):
    bad(tree, "fields: {a: 1}\n", "not a list")


def test_entry_not_mapping(tree):
    bad(tree, "fields:\n  - just a string\n", "entry 0: not a mapping")


def test_missing_key(tree):
    c = ("fields:\n  - message: demo.v1.Outer\n    field: plain\n"
         "    binding_owed_by: ADR-0051\n")
    bad(tree, c, "missing key(s) added_by")


def test_extra_key(tree):
    bad(tree, "fields:\n" + entry() + "    note: hi\n", "unexpected key(s) note")


def test_empty_string(tree):
    bad(tree, "fields:\n" + entry(by='""'), "non-empty string: added_by")


def test_record_outside_set(tree):
    bad(tree, "fields:\n" + entry(rec="ADR-9999"), "binding_owed_by")


def test_duplicate_pair(tree):
    bad(tree, "fields:\n" + entry() + entry(rec="ADR-0053"), "entry 1: duplicate")


def test_unknown_message(tree):
    bad(tree, "fields:\n" + entry("demo.v1.Nope", "plain"), "message demo.v1.Nope")


def test_unknown_field(tree):
    bad(tree, "fields:\n" + entry(field="absent"), "field absent")


@pytest.mark.parametrize("message,field", [
    ("demo.v1.Fake", "decoy_line"),
    ("demo.v1.Fake2", "decoy_block"),
])
def test_decoy_comment(tree, message, field):
    bad(tree, "fields:\n" + entry(message, field), "entry 0")


def test_field_in_different_message(tree):
    bad(tree, "fields:\n" + entry("demo.v1.Outer", "only_other"),
        "field only_other")


def test_release_with_invalid_file_exits_2(tree):
    bad(tree, "fields:\n" + entry(field="absent"), "entry 0", "--release")
