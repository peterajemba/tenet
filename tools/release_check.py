"""Check that this repository's version, citation and Zenodo DOIs agree.

Usage, from the repository root:

    python tools/release_check.py [--tag vX.Y] [--zenodo]

This tool is for Tenet's own releases, not for projects that use Tenet.

It reads the version in pyproject.toml, the tenet command, CITATION.cff, the
spec, the checker and the README, and the DOI in CITATION.cff, the README's badge and the README's
list of versions, and reports any two that differ.

Zenodo makes a version's DOI only after its release is published. So between a
release and the commit that adds its DOI, CITATION.cff names the DOI of the
version before. That is reported, not failed. It fails when it goes on: at the
next release, every earlier version must have its DOI in the README.

--tag vX.Y       also check the tag against the version, and that every earlier
                 version tag in this clone has a DOI in the README.
--zenodo         also ask zenodo.org whether each DOI in the README is the
                 record of the version it is listed for.

Exit code: 0 when all agree, 1 when something differs, 2 when Zenodo can't be
reached or the command is wrong.
"""
import json
import os
import re
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOI = r"10\.5281/zenodo\.\d+"
API = "https://zenodo.org/api/records/"

# (file, what it states, pattern whose one group is a version)
VERSIONS = (
    ("pyproject.toml", "the package version", r'(?m)^version = "([^"]+)"'),
    ("tenet/__init__.py", "the version the command prints", r'(?m)^__version__ = "([^"]+)"'),
    ("CITATION.cff", "the version to cite", r'(?m)^version: "?([^"\n]+)"?'),
    ("README.md", "the status line", r"early public release, version (\d+(?:\.\d+)+)"),
)
# These name the spec's version, which a release that changes only the tools may not raise.
SPEC_VERSIONS = (
    ("notation/SPEC.md", "the spec's title", r"(?m)^# Tenet, version (\S+)"),
    ("notation/SPEC.md", "the spec's credit line", r"Tenet Spec, version (\d+(?:\.\d+)+)"),
    ("notation/reqcheck.py", "the checker's spec version", r'(?m)^NOTATION_VERSION = "([^"]+)"'),
    ("README.md", "the credit line", r"Tenet Spec, version (\d+(?:\.\d+)+)"),
)


def number(version):
    return tuple(int(p) for p in version.split("."))


def read_files(root=ROOT):
    names = {n for n, _, _ in VERSIONS + SPEC_VERSIONS}
    out = {}
    for name in names:
        with open(os.path.join(root, name), encoding="utf-8") as f:
            out[name] = f.read()
    return out


def listed_dois(readme):
    """{version: DOI} from the README's 'version 0.4 ... with the DOI [10.5281/...]'."""
    pairs = re.findall(rf"[Vv]ersion (\d+(?:\.\d+)+) (?:is archived on Zenodo )?with the DOI \[({DOI})\]"
                       rf"\(https://doi\.org/({DOI})\)", readme)
    return {v: shown for v, shown, link in pairs if shown == link}


def check(files, tag=None, tags=()):
    """(problems, notes), each a list of lines."""
    problems, notes = [], []
    found = {}
    for name, what, pattern in VERSIONS + SPEC_VERSIONS:
        m = re.search(pattern, files[name])
        if m:
            found[(name, what)] = m.group(1)
        else:
            problems.append(f"{name}: can't find {what}")
    version = found.get(("CITATION.cff", "the version to cite"))
    if not version or not re.fullmatch(r"\d+(\.\d+)+", version):
        return problems + ["CITATION.cff: no version to compare the rest with"], notes
    for name, what, _ in VERSIONS:
        if found.get((name, what), version) != version:
            problems.append(f"{name}: {what} is {found[(name, what)]}, and CITATION.cff says {version}")
    spec = ".".join(version.split(".")[:2])
    for name, what, _ in SPEC_VERSIONS:
        if found.get((name, what), spec) != spec:
            problems.append(f"{name}: {what} is {found[(name, what)]}, not {spec}")

    readme = files["README.md"]
    listed = listed_dois(readme)
    m = re.search(rf'(?m)^doi: "?({DOI})"?', files["CITATION.cff"])
    cited = m.group(1) if m else None
    badge = set(re.findall(rf"\[!\[DOI\]\(https://zenodo\.org/badge/DOI/({DOI})\.svg\)\]\(https://doi\.org/({DOI})\)",
                           readme))
    if not cited:
        problems.append("CITATION.cff: no Zenodo DOI")
    else:
        if badge != {(cited, cited)}:
            problems.append(f"README.md: the DOI badge isn't {cited}, which CITATION.cff gives")
        of = [v for v, d in listed.items() if d == cited]
        if not of:
            problems.append(f"README.md: the list of versions doesn't have {cited}, which CITATION.cff gives")
        elif of[0] != version:
            older = [v for v in listed if number(v) < number(version)]
            if older and of[0] == max(older, key=number):
                notes.append(f"CITATION.cff cites version {version} with the DOI of version {of[0]}. Once "
                             f"version {version} is released, put its own DOI in CITATION.cff and the README.")
            else:
                problems.append(f"CITATION.cff: {cited} is the DOI of version {of[0]}, not of {version} "
                                "or the version before it")
    if len(set(listed.values())) != len(listed):
        problems.append("README.md: two versions are listed with one DOI")

    if tag is not None:
        if tag != f"v{version}":
            problems.append(f"the tag is {tag}, and CITATION.cff says version {version}")
        for t in tags:
            m = re.fullmatch(r"v(\d+(?:\.\d+)+)", t)
            if m and number(m.group(1)) < number(version) and m.group(1) not in listed:
                problems.append(f"README.md: version {m.group(1)} was released, and its DOI isn't listed")
    return problems, notes


def ask_zenodo(doi):
    request = urllib.request.Request(API + doi.rsplit(".", 1)[1], headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as reply:
        return json.load(reply)


def check_zenodo(listed, ask=ask_zenodo):
    problems = []
    for version, doi in listed.items():
        record = ask(doi)
        there = str(record.get("metadata", {}).get("version", "")).lstrip("v")
        if record.get("doi") != doi or there != version:
            problems.append(f"Zenodo: {doi} is version {there or 'unknown'}, and the README lists it "
                            f"as version {version}")
    return problems


def main(argv):
    tag, zenodo = None, False
    i = 0
    while i < len(argv):
        if argv[i] == "--tag" and i + 1 < len(argv):
            tag, i = argv[i + 1], i + 2
        elif argv[i] == "--zenodo":
            zenodo, i = True, i + 1
        else:
            print("Usage: python tools/release_check.py [--tag vX.Y] [--zenodo]", file=sys.stderr)
            return 2
    files = read_files()
    tags = subprocess.run(["git", "tag"], cwd=ROOT, capture_output=True, text=True).stdout.split() if tag else ()
    problems, notes = check(files, tag, tags)
    if zenodo:
        try:
            problems += check_zenodo(listed_dois(files["README.md"]))
        except (OSError, ValueError) as e:
            print(f"Zenodo can't be reached: {e}", file=sys.stderr)
            return 2
    for line in notes:
        print(f"Note: {line}")
    for line in problems:
        print(f"Differs: {line}")
    print("Release check:", "FAILED" if problems else "passed")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
