#!/usr/bin/env python3
"""Check the tracked list of provisional proto fields.

Usage:
    python3 scripts/check_provisional_fields.py [--release] [--file PATH]
                                                [--proto-root DIR]

Defaults are proto/provisional-fields.yaml and proto, relative to the repo
root (found from this script's location), so the script runs from any cwd.

Validation (always): the file parses, `fields` is a list, each entry is a
mapping with exactly the keys message, field, binding_owed_by and added_by,
each a non-empty string; binding_owed_by is in ALLOWED_RECORDS; no
(message, field) pair repeats; and each pair exists in the .proto files
under the proto root.

With --release, a valid file that lists any entry is refused.

Exit codes:
    0  pass (validate mode, or release with an empty list)
    1  release refused: the list has entries
    2  invalid file (one line per problem on stderr)
"""
import argparse
import re
import sys
from pathlib import Path

import yaml

# Records that may owe a field's binding. Add a later record here.
ALLOWED_RECORDS = ("ADR-0051", "ADR-0052", "ADR-0053")
KEYS = ("message", "field", "binding_owed_by", "added_by")

REPO = Path(__file__).resolve().parent.parent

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


def collect_fields(proto_root):
    found = set()
    for p in sorted(Path(proto_root).rglob("*.proto")):
        found |= parse_proto(p.read_text(encoding="utf-8"))
    return found


def validate(path, proto_root):
    """Return (entries, problems)."""
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as e:
        return [], [f"file: cannot be read as YAML ({type(e).__name__})"]
    if not isinstance(data, dict) or "fields" not in data:
        return [], ["file: top-level key 'fields' is missing"]
    entries = data["fields"]
    if not isinstance(entries, list):
        return [], ["file: 'fields' is not a list"]
    problems, seen, known = [], set(), None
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
        if known is None:
            known = collect_fields(proto_root)
        if (msg, fld) not in known:
            if not any(m == msg for m, _ in known):
                problems.append(f"{tag}: message {msg} not found in "
                                "the .proto files")
            else:
                problems.append(f"{tag}: field {fld} not found in "
                                f"message {msg}")
    return entries, problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--release", action="store_true")
    ap.add_argument("--file", default=str(REPO / "proto/provisional-fields.yaml"))
    ap.add_argument("--proto-root", default=str(REPO / "proto"))
    a = ap.parse_args(argv)
    entries, problems = validate(a.file, a.proto_root)
    if problems:
        for p in problems:
            print(f"provisional-fields: {p}", file=sys.stderr)
        return 2
    n = len(entries)
    if a.release:
        if n:
            print(f"provisional-fields: {n} provisional field(s) listed; "
                  "a release needs this file empty")
            for e in entries:
                print(f"  {e['message']}.{e['field']} (binding owed by "
                      f"{e['binding_owed_by']}, added by {e['added_by']})")
            return 1
        print("provisional-fields: none listed")
        return 0
    print(f"provisional-fields: {n} listed (allowed outside a release)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
