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

NAME_RE = re.compile(r"^(AUDIT|BRIEF|DESIGN|REVIEW|CITATIONS)-[0-9]{4}-[0-9]{2}-[0-9]{2}-.+\.md$")
DATE_IN_NAME = re.compile(r"^[A-Z]+-([0-9]{4}-[0-9]{2}-[0-9]{2})-")
ANCHOR_RE = re.compile(r"^\*\*Anchor:\*\*|· \*\*Anchor:\*\*", re.M)
HEADER = "| Artifact | Form | What was verified | When | Version | Where |"
SEP = "|---|---|---|---|---|---|"
MARKS = {
    "gen": ("<!-- evidence-index:generated:begin -->", "<!-- evidence-index:generated:end -->"),
    "hand": ("<!-- evidence-index:hand:begin -->", "<!-- evidence-index:hand:end -->"),
    "fleet": ("<!-- evidence-index:fleet:begin -->", "<!-- evidence-index:fleet:end -->"),
}
FORMS = {"finding document", "executed procedure", "test run", "measured pair"}
REPOS = ("openddil-contracts openddil-helm openddil-demo openddil-cm-service openddil-projector "
         "openddil-tactical-agents openddil-stack openddil-starter-kit").split()
ID_RE = re.compile(r"^EV-[0-9]{2,3}$")
DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
VER_RE = re.compile(r"^([0-9a-f]{7,40}|chart [0-9]+\.[0-9]+\.[0-9]+|not stated)$")
WHERE_REPO_RE = re.compile(r"^`(" + "|".join(REPOS) + r"):(\S+)`$")
WHERE_LINK_RE = re.compile(r"^\[[^\]]+\]\(([^)\s]+)\)$")
MAX_WHAT = 200
SITE_RE = re.compile(r"^[a-z][a-z0-9-]{0,62}$")
NO_DEPLOYMENT_FORMS = {"finding document", "test run"}  # may carry Site `n/a`
FC_RE = re.compile(r"^FC-[0-9]{2,3}$")


KINDS = "AUDIT|BRIEF|DESIGN|REVIEW|CITATIONS"
KIND_PREFIX_RE = re.compile(r"^(" + KINDS + r")-.*\.md$")
KIND_PREFIX_ANY_CASE_RE = re.compile(r"^(" + KINDS + r")-.*\.md$", re.IGNORECASE)
HAND_HEADER = "| ID | Form | What was verified | When | Version | Site | Where |"
HAND_SEP = "|---|---|---|---|---|---|---|"
FLEET_HEADER = "| ID | Claim | Sites | Rests on |"
FLEET_SEP = "|---|---|---|---|"


def finding_kind(name):
    """The kind a name starts with (as written, any case), or None.

    A name is finding-shaped when it starts with a kind and the next character
    is not a letter, so AUDIT.md and audit_x.md count but AUDITORS.md does not.
    """
    for k in KINDS.split("|"):
        if name[:len(k)].upper() == k and not name[len(k):len(k) + 1].isalpha():
            return name[:len(k)]
    return None


def undated_names(decisions):
    """Finding-shaped names that the index would silently skip.

    Only an upper-case kind, a dash, a date, directly in decisions/, with the
    extension .md, is indexed. A name that starts with a kind (any case, not
    followed by a letter) and has any of these is refused rather than left
    out: it sits in a subfolder, its extension is .markdown or .md in another
    case, the kind is not upper case, no dash follows the kind, or no
    YYYY-MM-DD date follows. The first of those that fails is the one named.
    """
    errs = []
    files = [q for q in decisions.rglob("*") if q.is_file()
             and q.suffix.lower() in (".md", ".markdown")]
    for p in sorted(files, key=lambda q: q.relative_to(decisions).as_posix()):
        kind = finding_kind(p.name)
        if kind is None:
            continue
        rel = p.relative_to(decisions).as_posix()
        if p.parent != decisions:
            errs.append(f"{rel}: a finding document sits directly in decisions/, not in a "
                        f"subfolder, or it is left out of the index")
        elif p.suffix != ".md":
            errs.append(f"{rel}: the extension must be .md, or it is left out of the index")
        elif kind != kind.upper():
            errs.append(f"{rel}: the kind must be upper case ({kind.upper()}-...), "
                        f"or it is left out of the index")
        elif p.name[len(kind)] != "-":
            errs.append(f"{rel}: the kind must be followed by a dash ({kind}-YYYY-MM-DD-topic.md), "
                        f"or it is left out of the index")
        elif not NAME_RE.match(p.name):
            errs.append(f"{rel}: the name needs a YYYY-MM-DD- date after the kind (for example "
                        f"{kind}-2026-01-31-topic.md), or it is left out of the index")
    return errs


def check_head(rows, which, header, sep):
    """Errors for a table whose first two non-blank lines are not header and separator."""
    if len(rows) < 2:
        return [f"{which} table: fewer than two lines; expected the header and separator rows"]
    errs = []
    if rows[0].strip() != header:
        errs.append(f"{which} table: first row is not the header {header!r}")
    if rows[1].strip() != sep:
        errs.append(f"{which} table: second row is not the separator {sep!r}")
    return errs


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
    """Return (errors, {EV id: site}) for the hand table."""
    rows = [l for l in table_lines if l.strip()]
    errs, seen, sites = check_head(rows, "hand", HAND_HEADER, HAND_SEP), set(), {}
    for line in rows[2:]:
        label = line.strip()[:60]
        cells = split_row(line)
        if len(cells) != 7:
            errs.append(f"hand row has {len(cells)} cells, not 7: {label}")
            continue
        i, form, what, when, ver, site, where = cells
        bad = []
        if not ID_RE.match(i):
            bad.append(f"ID {i!r} is not EV-NN or EV-NNN")
        elif i in seen:
            bad.append(f"ID {i} is duplicated")
        seen.add(i)
        sites[i] = site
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
        if site == "n/a":
            if form not in NO_DEPLOYMENT_FORMS:
                bad.append(f"Site 'n/a' is allowed only for {sorted(NO_DEPLOYMENT_FORMS)}, not {form!r}")
        elif site != "not stated" and not SITE_RE.match(site):
            bad.append(f"Site {site!r} is not a site id, 'not stated' or 'n/a'")
        m = WHERE_LINK_RE.match(where)
        if not WHERE_REPO_RE.match(where):
            if not m:
                bad.append(f"Where {where!r} is neither `REPO:PATH` with a known repo nor a [x](path) link")
            elif not (decisions / m.group(1)).is_file():
                bad.append(f"Where links to {m.group(1)!r}, which does not exist")
        for b in bad:
            errs.append(f"hand row {i or label}: {b}")
    return errs, sites


def check_fleet(table_lines, sites):
    """Shape of each fleet row, then the VE-5 rule: every site a fleet claim
    names needs a record of its own among the records the claim rests on."""
    rows = [l for l in table_lines if l.strip()]
    errs, seen = check_head(rows, "fleet", FLEET_HEADER, FLEET_SEP), set()
    for line in rows[2:]:
        label = line.strip()[:60]
        cells = split_row(line)
        if len(cells) != 4:
            errs.append(f"fleet row has {len(cells)} cells, not 4: {label}")
            continue
        i, claim, site_cell, rests = cells
        bad = []
        if not FC_RE.match(i):
            bad.append(f"ID {i!r} is not FC-NN or FC-NNN")
        elif i in seen:
            bad.append(f"ID {i} is duplicated")
        seen.add(i)
        if not claim:
            bad.append("Claim is empty")
        elif len(claim) > MAX_WHAT:
            bad.append(f"Claim is {len(claim)} characters (max {MAX_WHAT})")
        names = [x.strip() for x in site_cell.split(",")] if site_cell.strip() else []
        if not names:
            bad.append("Sites is empty")
        for n in names:
            if not SITE_RE.match(n):
                bad.append(f"Sites entry {n!r} is not a site id")
        for n in sorted({n for n in names if names.count(n) > 1}):
            bad.append(f"site {n} is listed twice")
        evs = [x.strip() for x in rests.split(",")] if rests.strip() else []
        if not evs:
            bad.append("Rests on is empty")
        known = []
        for e in evs:
            if not ID_RE.match(e):
                bad.append(f"Rests on entry {e!r} is not an EV ID")
            elif e not in sites:
                bad.append(f"Rests on {e}, which is not in the hand table")
            else:
                known.append(e)
        for n in names:
            if SITE_RE.match(n) and not any(sites[e] == n for e in known):
                bad.append(f"site {n} has no record of its own among {', '.join(evs)}")
        for b in bad:
            errs.append(f"{i or label}: {b}")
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
    fleet = locate(lines, "fleet")
    want = generated_rows(decisions)

    bad_names = undated_names(decisions)
    if a.write:
        if bad_names:
            print("FAIL: evidence index")
            for e in bad_names:
                print("  " + e)
            return 1
        if isinstance(gen, str):
            print("FAIL: " + gen)
            return 1
        lines[gen[0] + 1:gen[1]] = want
        index.write_text("\n".join(lines), encoding="utf-8", newline="")
        print(f"wrote {len(want) - 2} generated row(s)")
        return 0

    errs = list(bad_names)
    if isinstance(gen, str):
        errs.append(gen)
    else:
        have = lines[gen[0] + 1:gen[1]]
        if have != want:
            errs.append("the generated section is stale")
            errs.append("\n".join(difflib.unified_diff(have, want, "committed", "generated", lineterm="")))
            errs.append("run: python3 scripts/evidence-index.py --write")
    nhand = nfleet = 0
    sites = {}
    if isinstance(hand, str):
        errs.append(hand)
    else:
        table = [l for l in lines[hand[0] + 1:hand[1]] if l.lstrip().startswith("|")]
        nhand = max(len(table) - 2, 0)
        e, sites = check_hand(table, decisions)
        errs += e
    if isinstance(fleet, str):
        errs.append(fleet)
    else:
        table = [l for l in lines[fleet[0] + 1:fleet[1]] if l.lstrip().startswith("|")]
        nfleet = max(len(table) - 2, 0)
        errs += check_fleet(table, sites)
    if errs:
        print("FAIL: evidence index")
        for e in errs:
            print("  " + e.replace("\n", "\n  "))
        return 1
    print(f"evidence index clean: {len(want) - 2} generated row(s) match decisions/, "
          f"{nhand} hand row(s) and {nfleet} fleet row(s) well-formed "
          "(shape only; no row is checked for truth)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
