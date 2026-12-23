#!/usr/bin/env python3
"""Generate and check decisions/EVIDENCE-INDEX.md (ADR-0037, gap VE-1).

  evidence-index.py --write   regenerate the generated table in place
  evidence-index.py [--check] change nothing; print what is wrong and exit 1

The generated table has one row per finding document in decisions/. The hand
table is checked for shape only: that a row is true, or that the artifact it
cites exists in another repository, is not something this script can see.
Standard library only.
"""
import argparse
import difflib
import pathlib
import re
import sys

NAME_RE = re.compile(r"^(AUDIT|BRIEF|DESIGN|REVIEW|CITATIONS)-\d{4}-\d{2}-\d{2}-.+\.md$")
DATE_IN_NAME = re.compile(r"^[A-Z]+-(\d{4}-\d{2}-\d{2})-")
ANCHOR_RE = re.compile(r"^\*\*Anchor:\*\*|· \*\*Anchor:\*\*", re.M)
HEADER = "| Artifact | Form | What was verified | When | Version | Where |"
SEP = "|---|---|---|---|---|---|"
MARKS = {
    "gen": ("<!-- evidence-index:generated:begin -->", "<!-- evidence-index:generated:end -->"),
    "hand": ("<!-- evidence-index:hand:begin -->", "<!-- evidence-index:hand:end -->"),
}
FORMS = {"finding document", "executed procedure", "test run", "measured pair"}
REPOS = ("openddil-contracts openddil-helm openddil-demo openddil-cm-service openddil-projector "
         "openddil-tactical-agents openddil-stack openddil-starter-kit").split()
ID_RE = re.compile(r"^EV-\d{2,3}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
VER_RE = re.compile(r"^([0-9a-f]{7,40}|chart \d+\.\d+\.\d+|not stated)$")
WHERE_REPO_RE = re.compile(r"^`(" + "|".join(REPOS) + r"):(\S+)`$")
WHERE_LINK_RE = re.compile(r"^\[[^\]]+\]\(([^)\s]+)\)$")
MAX_WHAT = 200


def generated_rows(decisions):
    rows = []
    for p in sorted(decisions.iterdir(), key=lambda q: q.name):
        if not p.is_file() or not NAME_RE.match(p.name):
            continue
        text = p.read_text(encoding="utf-8")
        first = text.split("\n", 1)[0].rstrip("\r")
        title = re.sub(r"^# ", "", first).replace("|", "\\|")
        version = "stated in the document" if ANCHOR_RE.search(text) else "not stated"
        when = DATE_IN_NAME.match(p.name).group(1)
        rows.append(f"| {p.stem} | finding document | {title} | {when} | {version} | [{p.name}]({p.name}) |")
    return [HEADER, SEP] + rows


def locate(lines, kind):
    """Return (begin, end) line indexes, or an error string."""
    b, e = MARKS[kind]
    nb, ne = lines.count(b), lines.count(e)
    if nb != 1 or ne != 1:
        return f"{kind} markers: expected exactly one of each, found {nb} begin and {ne} end ({b} / {e})"
    ib, ie = lines.index(b), lines.index(e)
    if ib > ie:
        return f"{kind} markers: end comes before begin"
    return ib, ie


def split_row(line):
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|") and not inner.endswith("\\|"):
        inner = inner[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", inner)]


def check_hand(table_lines, decisions):
    errs, seen = [], set()
    rows = [l for l in table_lines if l.strip()]
    for line in rows[2:]:
        label = line.strip()[:60]
        cells = split_row(line)
        if len(cells) != 6:
            errs.append(f"hand row has {len(cells)} cells, not 6: {label}")
            continue
        i, form, what, when, ver, where = cells
        bad = []
        if not ID_RE.match(i):
            bad.append(f"ID {i!r} is not EV-NN or EV-NNN")
        elif i in seen:
            bad.append(f"ID {i} is duplicated")
        seen.add(i)
        if form not in FORMS:
            bad.append(f"Form {form!r} is not one of {sorted(FORMS)}")
        if not what:
            bad.append("What was verified is empty")
        elif len(what) > MAX_WHAT:
            bad.append(f"What was verified is {len(what)} characters (max {MAX_WHAT}); point, do not copy")
        if not DATE_RE.match(when):
            bad.append(f"When {when!r} is not YYYY-MM-DD")
        if not VER_RE.match(ver):
            bad.append(f"Version {ver!r} is not a 7-40 hex sha, 'chart X.Y.Z' or 'not stated'")
        m = WHERE_LINK_RE.match(where)
        if not WHERE_REPO_RE.match(where):
            if not m:
                bad.append(f"Where {where!r} is neither `REPO:PATH` with a known repo nor a [x](path) link")
            elif not (decisions / m.group(1)).is_file():
                bad.append(f"Where links to {m.group(1)!r}, which does not exist")
        for b in bad:
            errs.append(f"hand row {i or label}: {b}")
    return errs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    ap.add_argument("--root", type=pathlib.Path,
                    default=pathlib.Path(__file__).resolve().parent.parent)
    a = ap.parse_args(argv)
    decisions = a.root / "decisions"
    index = decisions / "EVIDENCE-INDEX.md"
    if not index.is_file():
        print(f"FAIL: {index} is missing")
        return 1
    lines = index.read_text(encoding="utf-8").split("\n")
    gen = locate(lines, "gen")
    hand = locate(lines, "hand")
    want = generated_rows(decisions)

    if a.write:
        if isinstance(gen, str):
            print("FAIL: " + gen)
            return 1
        lines[gen[0] + 1:gen[1]] = want
        index.write_text("\n".join(lines), encoding="utf-8", newline="")
        print(f"wrote {len(want) - 2} generated row(s)")
        return 0

    errs = []
    if isinstance(gen, str):
        errs.append(gen)
    else:
        have = lines[gen[0] + 1:gen[1]]
        if have != want:
            errs.append("the generated section is stale")
            errs.append("\n".join(difflib.unified_diff(have, want, "committed", "generated", lineterm="")))
            errs.append("run: python3 scripts/evidence-index.py --write")
    nhand = 0
    if isinstance(hand, str):
        errs.append(hand)
    else:
        table = [l for l in lines[hand[0] + 1:hand[1]] if l.lstrip().startswith("|")]
        nhand = max(len(table) - 2, 0)
        errs += check_hand(table, decisions)
    if errs:
        print("FAIL: evidence index")
        for e in errs:
            print("  " + e.replace("\n", "\n  "))
        return 1
    print(f"evidence index clean: {len(want) - 2} generated row(s) match decisions/, "
          f"{nhand} hand row(s) well-formed (shape only; no row is checked for truth)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
