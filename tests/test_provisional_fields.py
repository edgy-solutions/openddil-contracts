"""Tests for scripts/check_provisional_fields.py (no container, no port)."""
import os
import subprocess
import sys
import textwrap
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "check_provisional_fields.py"
WORKFLOW = REPO / ".github" / "workflows" / "provisional-fields.yml"
# A field that exists in the real .proto files.
REAL_MESSAGE, REAL_FIELD = "openddil.regional.v1.RegionFleetSummary", "region_id"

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


def run_files(f, root, *flags):
    r = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), "--file", str(f),
         "--proto-root", str(root), *flags],
        capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def test_real_file_validates():
    # This test runs validate mode only: the tests run on every pull request,
    # and a pull request may list a provisional field. The real file is also
    # run as a release further down, in a test that expects the refusal and
    # each listed release-kind name in it.
    r = subprocess.run([sys.executable, "-I", str(SCRIPT)],
                       capture_output=True, text=True, cwd="/")
    assert r.returncode == 0, r.stdout + r.stderr


def test_a_pull_request_that_lists_a_real_field_passes(tmp_path):
    # The list as a pull request following the rules would leave it: one
    # entry naming a field in the real .proto files. Every mode that runs on
    # a pull request or a main push passes; only a v tag refuses it.
    f = tmp_path / "pf.yaml"
    f.write_text("fields:\n" + entry(REAL_MESSAGE, REAL_FIELD))
    root = REPO / "proto"
    for flags in ([], ["--ref", "refs/pull/1/merge"],
                  ["--ref", "refs/heads/main"]):
        code, out, err = run_files(f, root, *flags)
        assert code == 0, (flags, out, err)
        assert "1 field(s) and 0 kind field name(s) listed" in out
    assert run_files(f, root, "--ref", "refs/tags/v1.0.0")[0] == 1


def test_the_parser_reads_the_real_protos():
    sys.path.insert(0, str(SCRIPT.parent))
    try:
        import check_provisional_fields as cpf
    finally:
        sys.path.pop(0)
    found, problems = cpf.collect_fields(REPO / "proto")
    assert problems == []
    assert (REAL_MESSAGE, REAL_FIELD) in found


@pytest.mark.parametrize("ref,code", [
    ("refs/tags/v1.0.0", 1),
    ("refs/tags/v", 1),
    ("refs/tags/release-1", 0),
    ("refs/tags/1.0.0", 0),
    ("refs/heads/main", 0),
    ("refs/heads/v1", 0),
    ("refs/pull/7/merge", 0),
])
def test_the_ref_picks_the_mode(tree, ref, code):
    assert run(tree, "fields:\n" + entry(), "--ref", ref)[0] == code
    assert run(tree, "fields: []\n", "--ref", ref)[0] == 0


@pytest.mark.parametrize("ref", ["", " "])
def test_an_empty_ref_is_refused(tree, ref):
    for content in ("fields: []\n", "fields:\n" + entry()):
        code, _, err = run(tree, content, "--ref", ref)
        assert code == 2, err
        assert "ref: empty" in err


def test_release_and_ref_together_are_refused(tree):
    assert run(tree, "fields: []\n", "--release", "--ref", "refs/heads/main")[0] == 2


def test_the_workflow_leaves_the_mode_to_the_script():
    wf = yaml.safe_load(WORKFLOW.read_text())
    assert wf["permissions"] == {"contents": "read"}
    steps = wf["jobs"]["check"]["steps"]
    runs = [s["run"].strip() for s in steps
            if "check_provisional_fields" in s.get("run", "")]
    assert runs == ['python3 scripts/check_provisional_fields.py --ref "$GITHUB_REF"']
    # A v tag push must reach the job whatever the commit changed.
    on = wf[True] if True in wf else wf["on"]
    assert on["push"]["tags"] == ["v*"]
    assert "paths" not in on["push"]


def test_empty_list(tree):
    assert run(tree, "fields: []\n")[0] == 0
    code, out, _ = run(tree, "fields: []\n", "--release")
    assert code == 0 and "none listed" in out


def test_one_valid_entry(tree):
    content = "fields:\n" + entry(rec="ADR-0052", by="feat/branch-a")
    code, out, _ = run(tree, content)
    assert code == 0 and "1 field(s) and 0 kind field name(s) listed" in out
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


@pytest.mark.parametrize("flags", [[], ["--release"]])
def test_missing_file_exits_2(tree, flags):
    tmp, root = tree
    code, _, err = run_files(tmp / "absent.yaml", root, *flags)
    assert code == 2 and "cannot be read" in err


@pytest.mark.parametrize("content,needle", [
    ("", "'fields' is missing"),
    ("fields:\n", "'fields' is not a list"),
    ("fields: null\n", "'fields' is not a list"),
])
@pytest.mark.parametrize("flags", [[], ["--release"]])
def test_empty_file_or_null_fields_exits_2(tree, content, needle, flags):
    bad(tree, content, needle, *flags)


@pytest.mark.parametrize("flags", [[], ["--release"]])
def test_non_utf8_file_exits_2(tree, flags):
    tmp, root = tree
    f = tmp / "pf.yaml"
    f.write_bytes(b"fields: []\n# \xff\xfe\n")
    code, _, err = run_files(f, root, *flags)
    assert code == 2, err
    assert "UTF-8" in err and "Traceback" not in err


@pytest.mark.parametrize("flags", [[], ["--release"]])
def test_non_utf8_proto_exits_2(tree, flags):
    tmp, root = tree
    (root / "broken.proto").write_bytes(b"message B { string x = 1; } // \xff\n")
    code, _, err = run(tree, "fields:\n" + entry(), *flags)
    assert code == 2, err
    assert "broken.proto" in err and "UTF-8" in err and "Traceback" not in err


@pytest.mark.parametrize("flags", [[], ["--release"], ["--ref", "refs/heads/main"]])
def test_non_utf8_proto_exits_2_with_an_empty_list(tree, flags):
    tmp, root = tree
    (root / "broken.proto").write_bytes(b"message B { string x = 1; } // \xff\n")
    code, _, err = run(tree, "fields: []\n", *flags)
    assert code == 2, err
    assert "broken.proto" in err and "UTF-8" in err and "Traceback" not in err


@pytest.mark.parametrize("flags", [[], ["--release"]])
def test_a_repeated_fields_key_is_refused(tree, flags):
    # safe_load keeps the last one, so this file would read as an empty list.
    bad(tree, "fields:\n" + entry() + "fields: []\n",
        "key repeated in one mapping (line 6)", *flags)


def test_a_key_repeated_inside_an_entry_is_refused(tree):
    c = "fields:\n" + entry() + "    field: other\n"
    bad(tree, c, "key repeated in one mapping (line 6)")


@pytest.mark.parametrize("flags", [[], ["--release"]])
def test_an_unknown_top_level_key_is_refused(tree, flags):
    bad(tree, "fields: []\nfeilds:\n" + entry(),
        "unexpected top-level key(s) feilds", *flags)


# A missing proto root, or one with no .proto file, gave no fields and no
# problem, so an empty list passed. Each is refused whatever the list holds.
ROOT_CONTENTS = ["fields: []\n", "fields:\n" + entry()]
ROOT_FLAGS = [[], ["--release"], ["--ref", "refs/tags/v1.0.0"],
              ["--ref", "refs/heads/main"]]


@pytest.mark.parametrize("content", ROOT_CONTENTS, ids=["empty-list", "one-entry"])
@pytest.mark.parametrize("flags", ROOT_FLAGS)
def test_a_missing_proto_root_is_refused(tmp_path, content, flags):
    f = tmp_path / "pf.yaml"
    f.write_text(content)
    code, _, err = run_files(f, tmp_path / "no-such-dir", *flags)
    assert code == 2, err
    assert "proto root is missing or not a directory" in err
    assert "Traceback" not in err


@pytest.mark.parametrize("content", ROOT_CONTENTS, ids=["empty-list", "one-entry"])
@pytest.mark.parametrize("flags", ROOT_FLAGS)
def test_a_proto_root_that_is_a_file_is_refused(tmp_path, content, flags):
    f = tmp_path / "pf.yaml"
    f.write_text(content)
    notdir = tmp_path / "demo.proto"
    notdir.write_text(PROTO)
    code, _, err = run_files(f, notdir, *flags)
    assert code == 2, err
    assert "proto root is missing or not a directory" in err


@pytest.mark.parametrize("content", ROOT_CONTENTS, ids=["empty-list", "one-entry"])
@pytest.mark.parametrize("flags", ROOT_FLAGS)
def test_a_proto_root_with_no_proto_file_is_refused(tmp_path, content, flags):
    f = tmp_path / "pf.yaml"
    f.write_text(content)
    root = tmp_path / "proto"
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "notes.txt").write_text("message X { string y = 1; }\n")
    code, _, err = run_files(f, root, *flags)
    assert code == 2, err
    assert "proto root holds no .proto file" in err


# .proto files that declare no field gave no fields and no problem, so an
# empty list passed. Each shape is refused whatever the list holds.
NO_FIELD_PROTOS = {
    "header-only": 'syntax = "proto3";\npackage demo.v1;\n',
    "enum-only": 'syntax = "proto3";\nenum Kind { KIND_UNSPECIFIED = 0; }\n',
    "empty-message": 'syntax = "proto3";\nmessage Empty {}\n',
    "commented-out": '// message X { string y = 1; }\n'
                     '/* message Z {\n  string w = 1;\n} */\n',
}


@pytest.mark.parametrize("proto", NO_FIELD_PROTOS.values(), ids=NO_FIELD_PROTOS.keys())
@pytest.mark.parametrize("content", ROOT_CONTENTS, ids=["empty-list", "one-entry"])
@pytest.mark.parametrize("flags", ROOT_FLAGS)
def test_protos_that_declare_no_field_are_refused(tmp_path, proto, content, flags):
    f = tmp_path / "pf.yaml"
    f.write_text(content)
    root = tmp_path / "proto"
    root.mkdir()
    (root / "a.proto").write_text(proto)
    code, _, err = run_files(f, root, *flags)
    assert code == 2, err
    assert "declare no field" in err
    assert "Traceback" not in err


def test_one_proto_with_a_field_beside_empty_ones_still_passes(tmp_path):
    f = tmp_path / "pf.yaml"
    f.write_text("fields: []\n")
    root = tmp_path / "proto"
    root.mkdir()
    (root / "a.proto").write_text(NO_FIELD_PROTOS["header-only"])
    (root / "b.proto").write_text(PROTO)
    code, out, err = run_files(f, root, "--release")
    assert code == 0, err
    assert "none listed" in out


def test_an_unreadable_proto_is_named_and_not_as_declaring_no_field(tmp_path):
    f = tmp_path / "pf.yaml"
    f.write_text("fields: []\n")
    root = tmp_path / "proto"
    root.mkdir()
    (root / "a.proto").write_bytes(b"\xff\xfe message X { string y = 1; }")
    code, _, err = run_files(f, root)
    assert code == 2, err
    assert "cannot be read as UTF-8" in err
    assert "declare no field" not in err


# A folder under the proto root that cannot be listed was skipped with no
# message, so a field elsewhere let the run pass with the folder's files
# unseen. Each such folder is named and the run exits 2.
@contextmanager
def unlistable(folder):
    folder.chmod(0)
    try:
        try:
            os.listdir(folder)
        except PermissionError:
            pass
        else:
            pytest.skip("this user can list a folder with no permissions")
        yield
    finally:
        folder.chmod(0o755)


@pytest.mark.parametrize("content", ROOT_CONTENTS, ids=["empty-list", "one-entry"])
@pytest.mark.parametrize("flags", ROOT_FLAGS)
def test_an_unlistable_folder_beside_a_field_is_refused(tmp_path, content, flags):
    f = tmp_path / "pf.yaml"
    f.write_text(content)
    root = tmp_path / "proto"
    (root / "hidden").mkdir(parents=True)
    (root / "demo.proto").write_text(PROTO)
    (root / "hidden" / "more.proto").write_text(PROTO)
    with unlistable(root / "hidden"):
        code, _, err = run_files(f, root, *flags)
    assert code == 2, err
    assert "proto: hidden under the proto root cannot be listed (PermissionError)" in err
    assert "Traceback" not in err


def test_an_unlistable_folder_alone_is_named_and_not_as_holding_no_proto(tmp_path):
    f = tmp_path / "pf.yaml"
    f.write_text("fields: []\n")
    root = tmp_path / "proto"
    (root / "hidden").mkdir(parents=True)
    (root / "hidden" / "more.proto").write_text(PROTO)
    with unlistable(root / "hidden"):
        code, _, err = run_files(f, root)
    assert code == 2, err
    assert "hidden under the proto root cannot be listed" in err
    assert "holds no .proto file" not in err
    assert "declare no field" not in err


def test_an_unlistable_proto_root_is_named(tmp_path):
    f = tmp_path / "pf.yaml"
    f.write_text("fields: []\n")
    root = tmp_path / "proto"
    root.mkdir()
    (root / "demo.proto").write_text(PROTO)
    with unlistable(root):
        code, _, err = run_files(f, root)
    assert code == 2, err
    assert "proto: the proto root cannot be listed (PermissionError)" in err


# os.walk does not follow a link to a folder, so the .proto files behind a
# linked folder went unseen and a field elsewhere let the run pass. Each such
# link is named and the run exits 2, whether it points inside the proto root
# or outside it.
@pytest.mark.parametrize("target", ["outside", "inside"])
@pytest.mark.parametrize("content", ROOT_CONTENTS, ids=["empty-list", "one-entry"])
@pytest.mark.parametrize("flags", ROOT_FLAGS)
def test_a_link_to_a_folder_beside_a_field_is_refused(tmp_path, content, flags, target):
    f = tmp_path / "pf.yaml"
    f.write_text(content)
    root = tmp_path / "proto"
    root.mkdir()
    (root / "demo.proto").write_text(PROTO)
    if target == "outside":
        dest = tmp_path / "elsewhere"
    else:
        dest = root / "real"
    dest.mkdir()
    (dest / "more.proto").write_text(PROTO.replace("demo.v1", "more.v1"))
    (root / "linked").symlink_to(dest, target_is_directory=True)
    code, _, err = run_files(f, root, *flags)
    assert code == 2, err
    assert ("proto: linked under the proto root is a link to a folder, "
            "which is not followed") in err
    assert "Traceback" not in err


def test_a_nested_link_to_a_folder_is_named_by_its_path(tmp_path):
    f = tmp_path / "pf.yaml"
    f.write_text("fields: []\n")
    root = tmp_path / "proto"
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "demo.proto").write_text(PROTO)
    (tmp_path / "elsewhere").mkdir()
    (root / "sub" / "linked").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    code, _, err = run_files(f, root)
    assert code == 2, err
    assert f"proto: {Path('sub') / 'linked'} under the proto root is a link to a folder" in err


def test_a_link_to_a_folder_alone_is_named_and_not_as_holding_no_proto(tmp_path):
    f = tmp_path / "pf.yaml"
    f.write_text("fields: []\n")
    root = tmp_path / "proto"
    root.mkdir()
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "more.proto").write_text(PROTO)
    (root / "linked").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    code, _, err = run_files(f, root)
    assert code == 2, err
    assert "linked under the proto root is a link to a folder" in err
    assert "holds no .proto file" not in err
    assert "declare no field" not in err


# os.walk lists a link whose target is missing among the file names, so one
# not named .proto was dropped with no word and the run passed. Each such
# link is named and the run exits 2, whatever its name.
@pytest.mark.parametrize("name", ["gone.proto", "gone.txt", "gone"])
@pytest.mark.parametrize("content", ROOT_CONTENTS, ids=["empty-list", "one-entry"])
@pytest.mark.parametrize("flags", ROOT_FLAGS)
def test_a_link_whose_target_is_missing_is_named_whatever_its_name(tmp_path, content, flags, name):
    f = tmp_path / "pf.yaml"
    f.write_text(content)
    root = tmp_path / "proto"
    (root / "sub").mkdir(parents=True)
    (root / "demo.proto").write_text(PROTO)
    (root / "sub" / name).symlink_to(tmp_path / "removed" / name)
    code, _, err = run_files(f, root, *flags)
    assert code == 2, err
    assert (f"proto: {Path('sub') / name} under the proto root is a link "
            f"whose target is missing") in err
    assert "cannot be read as UTF-8" not in err
    assert "Traceback" not in err


# A link to a .proto file whose target is there is still read: the field it
# alone declares is found.
def test_a_link_to_a_proto_file_is_still_read(tmp_path):
    f = tmp_path / "pf.yaml"
    f.write_text("fields:\n" + entry(message="more.v1.Outer"))
    root = tmp_path / "proto"
    root.mkdir()
    (root / "demo.proto").write_text(PROTO)
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "more.proto").write_text(PROTO.replace("demo.v1", "more.v1"))
    (root / "more.proto").symlink_to(tmp_path / "elsewhere" / "more.proto")
    code, out, err = run_files(f, root)
    assert code == 0, err
    assert "1 field(s) and 0 kind field name(s) listed" in out


# The same link in the proto root itself, not in a folder under it.
@pytest.mark.parametrize("name", ["gone.proto", "gone.txt", "gone"])
def test_a_link_whose_target_is_missing_in_the_root_itself_is_named(tmp_path, name):
    f = tmp_path / "pf.yaml"
    f.write_text("fields: []\n")
    root = tmp_path / "proto"
    root.mkdir()
    (root / "demo.proto").write_text(PROTO)
    (root / name).symlink_to(tmp_path / "removed" / name)
    code, _, err = run_files(f, root)
    assert code == 2, err
    assert f"proto: {name} under the proto root is a link whose target is missing" in err
    assert "Traceback" not in err


# A link to a link is followed to its end: read when the end is a .proto
# file that is there, named when the end is missing.
def test_a_link_to_a_link_to_a_proto_file_is_read(tmp_path):
    f = tmp_path / "pf.yaml"
    f.write_text("fields:\n" + entry(message="more.v1.Outer"))
    root = tmp_path / "proto"
    root.mkdir()
    (root / "demo.proto").write_text(PROTO)
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "more.proto").write_text(PROTO.replace("demo.v1", "more.v1"))
    (tmp_path / "elsewhere" / "hop.proto").symlink_to(tmp_path / "elsewhere" / "more.proto")
    (root / "more.proto").symlink_to(tmp_path / "elsewhere" / "hop.proto")
    code, out, err = run_files(f, root)
    assert code == 0, err
    assert "1 field(s) and 0 kind field name(s) listed" in out


@pytest.mark.parametrize("name", ["more.proto", "more.txt"])
def test_a_link_to_a_link_whose_target_is_missing_is_named(tmp_path, name):
    f = tmp_path / "pf.yaml"
    f.write_text("fields: []\n")
    root = tmp_path / "proto"
    root.mkdir()
    (root / "demo.proto").write_text(PROTO)
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "hop").symlink_to(tmp_path / "elsewhere" / "removed")
    (root / name).symlink_to(tmp_path / "elsewhere" / "hop")
    code, _, err = run_files(f, root)
    assert code == 2, err
    assert f"proto: {name} under the proto root is a link whose target is missing" in err
    assert "Traceback" not in err


# Links that lead back to themselves have no target at all. Each is named
# as a loop and the run exits 2, whatever its name.
@pytest.mark.parametrize("names", [("a.proto", "b.proto"), ("a.txt", "b"), ("self.proto",)])
@pytest.mark.parametrize("content", ROOT_CONTENTS, ids=["empty-list", "one-entry"])
@pytest.mark.parametrize("flags", ROOT_FLAGS)
def test_a_link_loop_is_named_whatever_its_name(tmp_path, content, flags, names):
    f = tmp_path / "pf.yaml"
    f.write_text(content)
    root = tmp_path / "proto"
    (root / "sub").mkdir(parents=True)
    (root / "demo.proto").write_text(PROTO)
    for i, name in enumerate(names):
        (root / "sub" / name).symlink_to(root / "sub" / names[(i + 1) % len(names)])
    code, _, err = run_files(f, root, *flags)
    assert code == 2, err
    for name in names:
        assert f"proto: {Path('sub') / name} under the proto root is a link that loops" in err
    assert "target is missing" not in err
    assert "cannot be read as UTF-8" not in err
    assert "Traceback" not in err


# A link whose target is there and whose name does not end in .proto stays
# ignored, as a plain file of that name is: the run passes, and a field
# only its target declares is not found.
def test_a_working_link_not_named_proto_stays_ignored(tmp_path):
    f = tmp_path / "pf.yaml"
    f.write_text("fields: []\n")
    root = tmp_path / "proto"
    root.mkdir()
    (root / "demo.proto").write_text(PROTO)
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "more.proto").write_text(PROTO.replace("demo.v1", "more.v1"))
    (root / "more.txt").symlink_to(tmp_path / "elsewhere" / "more.proto")
    (root / "more").symlink_to(tmp_path / "elsewhere" / "more.proto")
    code, out, err = run_files(f, root)
    assert code == 0, err
    assert "0 field(s) and 0 kind field name(s) listed" in out
    assert err == ""
    f.write_text("fields:\n" + entry(message="more.v1.Outer"))
    code, _, err = run_files(f, root)
    assert code == 2, err
    assert "message more.v1.Outer not found" in err


# A folder with no search permission hides what is in it from every
# examination. On some runtime versions the path checks raise there, and on
# others they answer no: the run crashed with a traceback, or went on with
# the entry unseen. Each such entry is named and the run exits 2.
@contextmanager
def unsearchable(folder, probe, mode=0):
    folder.chmod(mode)
    try:
        try:
            os.stat(probe)
        except PermissionError:
            pass
        else:
            pytest.skip("this user can search a folder with no search permission")
        yield
    finally:
        folder.chmod(0o755)


@pytest.mark.parametrize("name", ["kept.proto", "kept.txt", "kept"])
@pytest.mark.parametrize("content", ROOT_CONTENTS, ids=["empty-list", "one-entry"])
@pytest.mark.parametrize("flags", ROOT_FLAGS)
def test_a_link_whose_target_cannot_be_examined_is_named_whatever_its_name(tmp_path, content, flags, name):
    f = tmp_path / "pf.yaml"
    f.write_text(content)
    root = tmp_path / "proto"
    (root / "sub").mkdir(parents=True)
    (root / "demo.proto").write_text(PROTO)
    locked = tmp_path / "locked"
    locked.mkdir()
    (locked / name).write_text(PROTO.replace("demo.v1", "more.v1"))
    (root / "sub" / name).symlink_to(locked / name)
    with unsearchable(locked, locked / name):
        code, _, err = run_files(f, root, *flags)
    assert code == 2, err
    assert (f"proto: {Path('sub') / name} under the proto root is a link "
            f"whose target cannot be examined (PermissionError)") in err
    assert "target is missing" not in err
    assert "Traceback" not in err


@pytest.mark.parametrize("name", ["more.proto", "more.txt"])
def test_an_entry_in_a_folder_that_can_be_listed_but_not_searched_is_named(tmp_path, name):
    f = tmp_path / "pf.yaml"
    f.write_text("fields: []\n")
    root = tmp_path / "proto"
    (root / "sub").mkdir(parents=True)
    (root / "demo.proto").write_text(PROTO)
    (root / "sub" / name).write_text(PROTO.replace("demo.v1", "more.v1"))
    with unsearchable(root / "sub", root / "sub" / name, mode=0o400):
        code, _, err = run_files(f, root)
    assert code == 2, err
    assert (f"proto: {Path('sub') / name} under the proto root cannot be "
            f"examined (PermissionError)") in err
    assert "Traceback" not in err


def test_a_folder_in_a_folder_that_cannot_be_searched_is_named(tmp_path):
    f = tmp_path / "pf.yaml"
    f.write_text("fields: []\n")
    root = tmp_path / "proto"
    (root / "sub" / "deep").mkdir(parents=True)
    (root / "demo.proto").write_text(PROTO)
    (root / "sub" / "deep" / "more.proto").write_text(PROTO)
    with unsearchable(root / "sub", root / "sub" / "deep", mode=0o400):
        # Ask the listing what the walk will be told. Where the listing
        # gives each entry's type, the walk takes "deep" for a folder and
        # fails to list it. Where it does not, the type has to be looked
        # up, the lookup is refused, and the walk hands "deep" over as a
        # plain entry, which then cannot be examined.
        with os.scandir(root / "sub") as listing:
            (entry,) = listing
            try:
                seen_as_folder = entry.is_dir()
            except OSError:
                seen_as_folder = False
        code, _, err = run_files(f, root)
    assert code == 2, err
    named = f"proto: {Path('sub') / 'deep'} under the proto root cannot be "
    wording = "listed" if seen_as_folder else "examined"
    assert f"{named}{wording} (PermissionError)" in err
    assert err.count(named) == 1, err
    assert "Traceback" not in err


def test_a_proto_root_that_cannot_be_examined_is_named(tmp_path):
    f = tmp_path / "pf.yaml"
    f.write_text("fields: []\n")
    locked = tmp_path / "locked"
    root = locked / "proto"
    root.mkdir(parents=True)
    (root / "demo.proto").write_text(PROTO)
    with unsearchable(locked, root):
        code, _, err = run_files(f, root)
    assert code == 2, err
    assert "proto: the proto root cannot be examined (PermissionError)" in err
    assert "missing or not a directory" not in err
    assert "Traceback" not in err


# The same refusals with the failure made by hand, so they are held on any
# runtime version and for a user that no permission stops: whatever error
# the examination raises, the entry gets words and nothing is raised.
def _load_script():
    sys.path.insert(0, str(SCRIPT.parent))
    try:
        import check_provisional_fields as cpf
    finally:
        sys.path.pop(0)
    return cpf


@pytest.mark.parametrize("error, shown", [
    (PermissionError(13, "denied"), "PermissionError"),
    (OSError(5, "input/output error"), "OSError"),
])
def test_any_error_examining_a_link_target_is_named_not_raised(tmp_path, monkeypatch, error, shown):
    cpf = _load_script()
    root = tmp_path / "proto"
    root.mkdir()
    (root / "demo.proto").write_text(PROTO)
    (tmp_path / "kept.txt").write_text("kept")
    (root / "kept.txt").symlink_to(tmp_path / "kept.txt")
    real_stat = os.stat

    def stat(path, *args, **kwargs):
        if Path(path) == root / "kept.txt":
            raise error
        return real_stat(path, *args, **kwargs)

    monkeypatch.setattr(cpf.os, "stat", stat)
    found, problems = cpf.collect_fields(root)
    assert problems == [f"proto: kept.txt under the proto root is a link "
                        f"whose target cannot be examined ({shown})"]


def test_any_error_examining_an_entry_is_named_not_raised(tmp_path, monkeypatch):
    cpf = _load_script()
    root = tmp_path / "proto"
    root.mkdir()
    (root / "demo.proto").write_text(PROTO)
    (root / "more.proto").write_text(PROTO)
    real_lstat = os.lstat

    def lstat(path, *args, **kwargs):
        if Path(path) == root / "more.proto":
            raise PermissionError(13, "denied")
        return real_lstat(path, *args, **kwargs)

    monkeypatch.setattr(cpf.os, "lstat", lstat)
    found, problems = cpf.collect_fields(root)
    assert problems == ["proto: more.proto under the proto root cannot be "
                        "examined (PermissionError)"]


# A key given by a merge key and by the entry itself is not a repeat in the
# node, and safe_load keeps the entry's own: here the second entry would read
# as Outer.many and pass. Merge keys are refused outright.
MERGED = ("fields:\n"
          "  - &base\n"
          "    message: demo.v1.Outer\n"
          "    field: plain\n"
          "    binding_owed_by: ADR-0051\n"
          "    added_by: feat/x\n"
          "  - <<: *base\n"
          "    field: many\n")


@pytest.mark.parametrize("flags", [[], ["--release"]])
def test_a_merge_key_is_refused(tree, flags):
    bad(tree, MERGED, "a merge key (<<) at line 7", *flags)


def test_a_merge_key_with_no_override_is_refused(tree):
    c = ("fields:\n  - &base\n    message: demo.v1.Outer\n    field: plain\n"
         "    binding_owed_by: ADR-0051\n    added_by: feat/x\n"
         "  - {<<: *base}\n")
    bad(tree, c, "a merge key (<<) at line 7")


def test_an_alias_without_a_merge_key_is_still_a_duplicate(tree):
    c = ("fields:\n  - &base\n    message: demo.v1.Outer\n    field: plain\n"
         "    binding_owed_by: ADR-0051\n    added_by: feat/x\n"
         "  - *base\n")
    bad(tree, c, "duplicate of an earlier entry")


# Kind field names: the JSON field names of intake kinds, held in the second
# list. They are checked for shape only.
KIND_NAMES = ["release_id", "asset_id", "owning_tier", "label", "on_behalf_of",
              "approval_chain", "approval_chain[].subject", "task_refs",
              "task", "answers_event"]
REAL_FILE = REPO / "proto" / "provisional-fields.yaml"


def kind(kind="WorkRelease", field="release_id", rec="ADR-0052",
         by="feat/work-release-kind"):
    return (f"  - kind: {kind}\n    field: {field}\n"
            f"    binding_owed_by: {rec}\n    added_by: {by}\n")


def run_real(*flags):
    r = subprocess.run([sys.executable, "-I", str(SCRIPT), *flags],
                       capture_output=True, text=True, cwd="/")
    return r.returncode, r.stdout, r.stderr


def real_counts():
    """The real file and how many entries each of its sections holds. A
    pull request may list a field or another kind's names, so the tests on
    the real file take the counts from it and pin only the release kind's
    names."""
    data = yaml.safe_load(REAL_FILE.read_text())
    return data, len(data.get("fields") or []), len(data.get("kind_fields") or [])


def test_the_real_file_holds_the_release_kind_names_in_order():
    data, n, k = real_counts()
    release = [e for e in data["kind_fields"] if e["kind"] == "WorkRelease"]
    assert [e["field"] for e in release] == KIND_NAMES
    assert all(e["binding_owed_by"] == "ADR-0052"
               and e["added_by"] == "feat/work-release-kind"
               for e in release)
    code, out, err = run_real()
    assert code == 0, err
    assert f"{n} field(s) and {k} kind field name(s) listed" in out


@pytest.mark.parametrize("flags", [["--release"], ["--ref", "refs/tags/v1.0.0"]])
def test_the_real_file_is_refused_in_a_release(flags):
    _, n, k = real_counts()
    code, out, _ = run_real(*flags)
    assert code == 1
    assert f"{n} provisional field(s) and {k} kind field name(s) listed" in out
    lines = out.splitlines()
    for name in KIND_NAMES:
        line = (f"  kind WorkRelease.{name} (binding owed by ADR-0052, "
                "added by feat/work-release-kind)")
        assert lines.count(line) == 1, name
    assert sum(ln.startswith("  kind WorkRelease.") for ln in lines) \
        == len(KIND_NAMES)


def test_a_kind_entry_alone_passes_validation_and_fails_a_release(tree):
    c = "fields: []\nkind_fields:\n" + kind()
    code, out, _ = run(tree, c)
    assert code == 0
    assert "0 field(s) and 1 kind field name(s) listed" in out
    code, out, _ = run(tree, c, "--release")
    assert code == 1
    assert "  kind WorkRelease.release_id (binding owed by ADR-0052, " \
           "added by feat/work-release-kind)" in out
    assert run(tree, c, "--ref", "refs/tags/v1.0.0")[0] == 1
    assert run(tree, c, "--ref", "refs/heads/main")[0] == 0


@pytest.mark.parametrize("content", ["fields: []\nkind_fields: []\n",
                                     "fields: []\n"],
                         ids=["empty-kind-list", "no-kind-key"])
def test_empty_or_absent_kind_list_passes_a_release(tree, content):
    code, out, _ = run(tree, content, "--release")
    assert code == 0 and "none listed" in out
    assert run(tree, content)[0] == 0


def test_a_proto_entry_and_a_kind_entry_are_both_listed(tree):
    c = "fields:\n" + entry() + "kind_fields:\n" + kind()
    code, out, _ = run(tree, c, "--release")
    assert code == 1
    assert "1 provisional field(s) and 1 kind field name(s) listed" in out
    assert "  demo.v1.Outer.plain" in out and "  kind WorkRelease." in out


def test_a_kind_entry_is_not_looked_up_in_the_proto_files(tree):
    c = "fields: []\nkind_fields:\n" + kind("NoSuchKind", "no_such[].field")
    assert run(tree, c)[0] == 0


KIND_PROBLEMS = [
    ("  - just a string\n", "kind entry 0: not a mapping"),
    ("  - kind: K\n    field: f\n    binding_owed_by: ADR-0052\n",
     "kind entry 0: missing key(s) added_by"),
    (kind() + "    note: hi\n", "kind entry 0: unexpected key(s) note"),
    (kind(by='""'), "kind entry 0: key(s) not a non-empty string: added_by"),
    (kind(rec="ADR-9999"), "kind entry 0: binding_owed_by is not one of"),
    (kind() + kind(rec="ADR-0053"),
     "kind entry 1: duplicate of an earlier entry for WorkRelease.release_id"),
]


@pytest.mark.parametrize("flags", [[], ["--release"], ["--ref", "refs/heads/main"],
                                   ["--ref", "refs/tags/v1.0.0"]])
@pytest.mark.parametrize("body,needle", KIND_PROBLEMS)
def test_each_kind_entry_problem_exits_2(tree, body, needle, flags):
    bad(tree, "fields: []\nkind_fields:\n" + body, needle, *flags)


@pytest.mark.parametrize("flags", [[], ["--release"]])
@pytest.mark.parametrize("value", ["{a: 1}", "null", "text"])
def test_kind_fields_not_a_list_exits_2(tree, value, flags):
    bad(tree, f"fields: []\nkind_fields: {value}\n",
        "file: 'kind_fields' is not a list", *flags)


@pytest.mark.parametrize("flags", [[], ["--release"]])
def test_the_top_level_message_does_not_list_kind_fields(tree, flags):
    code, _, err = run(tree, "fields: []\nkind_fields: []\nfeilds: 1\n", *flags)
    assert code == 2
    assert "unexpected top-level key(s) feilds" in err
    assert "kind_fields" not in err


@pytest.mark.parametrize("flags", [[], ["--release"]])
def test_a_repeated_kind_fields_key_is_refused(tree, flags):
    bad(tree, "fields: []\nkind_fields:\n" + kind() + "kind_fields: []\n",
        "key repeated in one mapping (line 7)", *flags)


@pytest.mark.parametrize("flags", [[], ["--release"]])
def test_a_merge_key_inside_kind_fields_is_refused(tree, flags):
    c = ("fields: []\nkind_fields:\n  - &base\n    kind: K\n    field: f\n"
         "    binding_owed_by: ADR-0052\n    added_by: feat/x\n"
         "  - <<: *base\n    field: g\n")
    bad(tree, c, "a merge key (<<) at line 8", *flags)
