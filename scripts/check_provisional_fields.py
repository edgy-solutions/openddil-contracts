#!/usr/bin/env python3
"""Check the tracked list of provisional proto fields and kind field names.

Usage:
    python3 scripts/check_provisional_fields.py [--release | --ref REF]
                                                [--file PATH] [--proto-root DIR]

Defaults are proto/provisional-fields.yaml and proto, relative to the repo
root (found from this script's location), so the script runs from any cwd.

Validation (always), even when the list is empty: the proto root is a
directory that can be examined; every folder under it can be listed, none
is a link to a folder, which the walk would not follow, and no entry,
whatever its name, is a link whose target is missing, a link that loops,
or an entry or link target that cannot be examined; it holds at least one
.proto file; every .proto under it reads as UTF-8; and together they
declare at least one field. The file parses, with no key repeated in any mapping and no
merge key (<<), which could repeat a key unseen; `fields` is its only top-level key and is a list; each entry is a
mapping with exactly the keys message, field, binding_owed_by and added_by,
each a non-empty string; binding_owed_by is in ALLOWED_RECORDS; no
(message, field) pair repeats; and each pair exists in the .proto files
under the proto root.

The file may also hold a second top-level list, `kind_fields` (optional; a
file without it lists none): the JSON field names of intake kinds, whose
schema lives in another repository. Each entry is a mapping with exactly the
keys kind, field (a nested name is written as its path, such as
approval_chain[].subject), binding_owed_by and added_by, each a non-empty
string; binding_owed_by is in ALLOWED_RECORDS; no (kind, field) pair repeats.
Kind entries are checked for SHAPE ONLY: this repository holds no kind
schema, so a kind entry is not compared with the .proto files or anything
else.

With --release, a valid file that lists any entry in either list is refused.

--ref takes a git ref, such as the workflow's GITHUB_REF, and picks the mode
from it: a tag starting with v (refs/tags/v...) is checked as a release,
anything else only validated. This is the one place that choice is made. A
tag that does not start with v is not gated. An empty ref is refused (exit
2), because it cannot tell a release from a branch. With neither flag the
list is only validated, for a local run.

Nothing in this repository builds or publishes a release, so a refused tag
run shows red and stops nothing by itself. A provisional field that is not
listed is not caught: the check compares the list with the .proto files and
does not look for unlisted fields.

Exit codes:
    0  pass (validate mode, or release with both lists empty)
    1  release refused: either list has entries
    2  invalid file, a file or .proto that cannot be read as UTF-8, a proto
       root that is missing or cannot be examined, has a folder that
       cannot be listed, a link to a folder, a link whose target is
       missing, a link that loops or an entry or link target that cannot
       be examined, holds no .proto file or holds only .proto files that
       declare no field, or an empty --ref (one line per problem on
       stderr)
"""
import argparse
import errno
import os
import re
import stat
import sys
from pathlib import Path

import yaml

# Records that may owe a field's binding. Add a later record here.
ALLOWED_RECORDS = ("ADR-0051", "ADR-0052", "ADR-0053")
KEYS = ("message", "field", "binding_owed_by", "added_by")
KIND_KEYS = ("kind", "field", "binding_owed_by", "added_by")

REPO = Path(__file__).resolve().parent.parent
RELEASE_REF_PREFIX = "refs/tags/v"

_FIELD_RE = re.compile(
    r"^(?:(?:optional|repeated|required)\s+)?"
    r"(?:map\s*<[^>]*>|\.?[\w.]+)\s+(\w+)\s*=\s*\d+"
)
_NON_FIELD = ("option", "reserved", "extensions", "syntax", "package",
              "import", "edition", "extend")
_PACKAGE_RE = re.compile(r"^package\s+([\w.]+)$")
_BLOCK_RE = re.compile(r"^(message|oneof|enum|service|extend|group)\b\s*(\w*)")


def _strip_comments(text):
    """Remove // and /* */ comments, leaving string literals intact."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            out.append(" ")
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def parse_proto(text):
    """Return a set of (fully qualified message, field) pairs."""
    text = _strip_comments(text)
    package = ""
    stack = []  # (kind, name)
    found = set()
    for m in re.finditer(r"[^;{}]*[;{}]", text):
        chunk = m.group(0)
        term, body = chunk[-1], " ".join(chunk[:-1].split())
        if term == "}":
            if stack:
                stack.pop()
            continue
        if term == "{":
            b = _BLOCK_RE.match(body)
            stack.append((b.group(1), b.group(2)) if b else ("other", ""))
            continue
        pm = _PACKAGE_RE.match(body)
        if pm and not stack:
            package = pm.group(1)
            continue
        if not stack or stack[-1][0] not in ("message", "oneof"):
            continue
        if body.split(" ", 1)[0] in _NON_FIELD:
            continue
        fm = _FIELD_RE.match(body)
        if fm:
            names = [nm for kind, nm in stack if kind == "message"]
            qual = ".".join(([package] if package else []) + names)
            found.add((qual, fm.group(1)))
    return found


def is_release_ref(ref):
    """True when a git ref names a release tag: refs/tags/v..."""
    return ref.startswith(RELEASE_REF_PREFIX)


class RepeatedKey(yaml.YAMLError):
    """A key appears twice in one mapping; safe_load would keep the last."""

    def __init__(self, line):
        super().__init__(f"a key repeated in one mapping (line {line})")
        self.line = line


class MergeKey(yaml.YAMLError):
    """A merge key (<<): its keys and the mapping's own could repeat unseen."""

    def __init__(self, line):
        super().__init__(f"a merge key (<<) at line {line}; write each entry "
                         "out in full")
        self.line = line


_MERGE_TAG = "tag:yaml.org,2002:merge"


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that refuses a key repeated in one mapping, and merge keys.

    A key given both by a merge key and by the mapping itself is not a
    repeat in the node, and safe_load keeps the mapping's own, so merge keys
    are refused outright.
    """

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key_node, _ in node.value:
            if key_node.tag == _MERGE_TAG:
                raise MergeKey(key_node.start_mark.line + 1)
            key = self.construct_object(key_node, deep=deep)
            try:
                repeated = key in seen
                seen.add(key)
            except TypeError:  # an unhashable key; the base loader refuses it
                repeated = False
            if repeated:
                raise RepeatedKey(key_node.start_mark.line + 1)
        return super().construct_mapping(node, deep=deep)


def _entry_problem(path):
    """Return None for an entry that is no link, or a link whose target is
    there; otherwise the words for what is wrong with it.

    os.lstat and os.stat are called here, not Path.is_symlink and
    Path.exists: for an entry or a target in a folder that cannot be
    searched, those raise on some runtime versions and answer no on
    others, so the run either crashed or passed with the entry unseen.
    Here every such entry gets words, on every version."""
    try:
        is_link = stat.S_ISLNK(os.lstat(path).st_mode)
    except OSError as err:
        return f"cannot be examined ({type(err).__name__})"
    if not is_link:
        return None
    try:
        os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return "is a link whose target is missing"
    except OSError as err:
        if err.errno == errno.ELOOP:
            return "is a link that loops"
        return (f"is a link whose target cannot be examined "
                f"({type(err).__name__})")
    return None


def _walk_protos(root):
    """Return (sorted .proto paths, problems), one problem per folder that
    cannot be listed, one per link to a folder, and one per file entry that
    is a link whose target is missing, a link that loops, or an entry or
    link target that cannot be examined. Path.rglob skips a folder that
    cannot be listed with no error, and os.walk does not follow a link to
    a folder, so the files behind either went unseen. os.walk lists a link
    with no usable target among the file names, so it was dropped with no
    word unless its name ended in .proto; it is named whatever its name,
    since what it pointed to cannot be known."""
    protos, problems = [], []

    def unlisted(err):
        where = Path(err.filename) if err.filename else root
        rel = where.relative_to(root) if where != root else None
        name = f"{rel} under the proto root" if rel else "the proto root"
        problems.append(f"proto: {name} cannot be listed "
                        f"({type(err).__name__})")

    for dirpath, dirnames, filenames in os.walk(root, onerror=unlisted):
        dirnames.sort()
        for d in dirnames:
            link = Path(dirpath) / d
            try:
                is_link = stat.S_ISLNK(os.lstat(link).st_mode)
            except OSError:
                # Nothing is said here because the walk says it. The walk
                # descends into every name in this list unless it can see
                # that the name is a link, and what refuses the look here
                # refuses that one too. So the walk tries to list the
                # folder, is refused for the same cause, and the refusal
                # is named above as a folder that cannot be listed.
                continue
            if is_link:
                problems.append(f"proto: {link.relative_to(root)} under the "
                                f"proto root is a link to a folder, which is "
                                f"not followed")
        for f in filenames:
            path = Path(dirpath) / f
            wrong = _entry_problem(path)
            if wrong:
                problems.append(f"proto: {path.relative_to(root)} under the "
                                f"proto root {wrong}")
            elif f.endswith(".proto"):
                protos.append(path)
    return sorted(protos), problems


def collect_fields(proto_root):
    """Return (pairs, problems).

    A .proto that is not UTF-8 is a problem, and so is a proto root that is
    not a directory, holds no .proto file, or holds .proto files that
    declare no field: each would otherwise give no fields and no problem,
    so an empty list would pass. A folder under the root that cannot be
    listed is a problem too, and so is a link to a folder: the files in
    either would go unseen. So is a link whose target is missing, a link
    that loops, and an entry or a link target that cannot be examined,
    whatever its name. A proto root that cannot be examined is a problem of
    its own.
    """
    found, problems = set(), []
    root = Path(proto_root)
    try:
        root_is_dir = stat.S_ISDIR(os.stat(root).st_mode)
    except (FileNotFoundError, NotADirectoryError):
        root_is_dir = False
    except OSError as err:
        return found, [f"proto: the proto root cannot be examined "
                       f"({type(err).__name__})"]
    if not root_is_dir:
        return found, ["proto: the proto root is missing or not a directory"]
    protos, problems = _walk_protos(root)
    if not protos and not problems:
        return found, ["proto: the proto root holds no .proto file"]
    for p in protos:
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            problems.append(f"proto: {p.relative_to(root)} cannot be read "
                            f"as UTF-8 text ({type(e).__name__})")
            continue
        found |= parse_proto(text)
    if not found and not problems:
        problems.append("proto: the .proto files under the proto root "
                        "declare no field")
    return found, problems


def validate(path, proto_root):
    """Return (entries, kind_entries, problems).

    The .proto files are read first, so one that cannot be read is a problem
    even when the list is empty.
    """
    known, proto_problems = collect_fields(proto_root)
    if proto_problems:
        return [], [], proto_problems
    try:
        data = yaml.load(Path(path).read_text(encoding="utf-8"),
                         Loader=_UniqueKeyLoader)
    except (RepeatedKey, MergeKey) as e:
        return [], [], [f"file: {e}"]
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as e:
        return [], [], ["file: cannot be read as UTF-8 YAML "
                        f"({type(e).__name__})"]
    if not isinstance(data, dict) or "fields" not in data:
        return [], [], ["file: top-level key 'fields' is missing"]
    other = [str(k) for k in data if k not in ("fields", "kind_fields")]
    if other:
        return [], [], [f"file: unexpected top-level key(s) {', '.join(other)}"]
    entries = data["fields"]
    if not isinstance(entries, list):
        return [], [], ["file: 'fields' is not a list"]
    kind_entries = data.get("kind_fields", [])
    if not isinstance(kind_entries, list):
        return [], [], ["file: 'kind_fields' is not a list"]
    problems, seen = [], set()
    for i, e in enumerate(entries):
        tag = f"entry {i}"
        if not isinstance(e, dict):
            problems.append(f"{tag}: not a mapping")
            continue
        missing = [k for k in KEYS if k not in e]
        extra = [str(k) for k in e if k not in KEYS]
        if missing:
            problems.append(f"{tag}: missing key(s) {', '.join(missing)}")
        if extra:
            problems.append(f"{tag}: unexpected key(s) {', '.join(extra)}")
        bad = [k for k in KEYS if k in e
               and (not isinstance(e[k], str) or not e[k].strip())]
        if bad:
            problems.append(f"{tag}: key(s) not a non-empty string: "
                            f"{', '.join(bad)}")
        if missing or extra or bad:
            continue
        msg, fld = e["message"], e["field"]
        if e["binding_owed_by"] not in ALLOWED_RECORDS:
            problems.append(f"{tag}: binding_owed_by is not one of "
                            f"{', '.join(ALLOWED_RECORDS)}")
        if (msg, fld) in seen:
            problems.append(f"{tag}: duplicate of an earlier entry for "
                            f"{msg}.{fld}")
        seen.add((msg, fld))
        if (msg, fld) not in known:
            if not any(m == msg for m, _ in known):
                problems.append(f"{tag}: message {msg} not found in "
                                "the .proto files")
            else:
                problems.append(f"{tag}: field {fld} not found in "
                                f"message {msg}")
    seen_kinds = set()
    for i, e in enumerate(kind_entries):
        tag = f"kind entry {i}"
        if not isinstance(e, dict):
            problems.append(f"{tag}: not a mapping")
            continue
        missing = [k for k in KIND_KEYS if k not in e]
        extra = [str(k) for k in e if k not in KIND_KEYS]
        if missing:
            problems.append(f"{tag}: missing key(s) {', '.join(missing)}")
        if extra:
            problems.append(f"{tag}: unexpected key(s) {', '.join(extra)}")
        bad = [k for k in KIND_KEYS if k in e
               and (not isinstance(e[k], str) or not e[k].strip())]
        if bad:
            problems.append(f"{tag}: key(s) not a non-empty string: "
                            f"{', '.join(bad)}")
        if missing or extra or bad:
            continue
        if e["binding_owed_by"] not in ALLOWED_RECORDS:
            problems.append(f"{tag}: binding_owed_by is not one of "
                            f"{', '.join(ALLOWED_RECORDS)}")
        pair = (e["kind"], e["field"])
        if pair in seen_kinds:
            problems.append(f"{tag}: duplicate of an earlier entry for "
                            f"{pair[0]}.{pair[1]}")
        seen_kinds.add(pair)
    return entries, kind_entries, problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--release", action="store_true")
    mode.add_argument("--ref", help="a git ref; refs/tags/v... is a release")
    ap.add_argument("--file", default=str(REPO / "proto/provisional-fields.yaml"))
    ap.add_argument("--proto-root", default=str(REPO / "proto"))
    a = ap.parse_args(argv)
    if a.ref is not None and not a.ref.strip():
        print("provisional-fields: ref: empty; it cannot tell a release "
              "from a branch", file=sys.stderr)
        return 2
    entries, kind_entries, problems = validate(a.file, a.proto_root)
    if problems:
        for p in problems:
            print(f"provisional-fields: {p}", file=sys.stderr)
        return 2
    n, k = len(entries), len(kind_entries)
    release = a.release or (a.ref is not None and is_release_ref(a.ref))
    if release:
        if n or k:
            print(f"provisional-fields: {n} provisional field(s) and {k} "
                  "kind field name(s) listed; a release needs this file "
                  "empty")
            for e in entries:
                print(f"  {e['message']}.{e['field']} (binding owed by "
                      f"{e['binding_owed_by']}, added by {e['added_by']})")
            for e in kind_entries:
                print(f"  kind {e['kind']}.{e['field']} (binding owed by "
                      f"{e['binding_owed_by']}, added by {e['added_by']})")
            return 1
        print("provisional-fields: none listed")
        return 0
    print(f"provisional-fields: {n} field(s) and {k} kind field name(s) "
          "listed (allowed outside a release)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
