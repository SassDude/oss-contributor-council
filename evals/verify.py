"""Validate the offline answer key without importing or running any fixture."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def check_span(directory, ref):
    path = (directory / ref["file"]).resolve()
    start, end = ref["line_start"], ref["line_end"]
    where = f"{ref['file']}:{start}-{end}"
    if not path.is_relative_to(directory) or not path.is_file():
        raise ValueError(f"{where} is outside the fixture or missing")
    lines = path.read_text(encoding="utf-8").splitlines()
    if type(start) is not int or type(end) is not int or not 1 <= start <= end <= len(lines):
        raise ValueError(f"Invalid range {where}")
    anchors = ref["anchors"]
    if not isinstance(anchors, list) or len(anchors) != end - start + 1:
        raise ValueError(f"Expected one anchor per line at {where}")
    for number, anchor in enumerate(anchors, start):
        if not isinstance(anchor, str) or not anchor.strip() or anchor not in lines[number - 1]:
            raise ValueError(f"Anchor mismatch at {ref['file']}:{number}")
    return len(anchors)


def verify(key):
    fixtures = key["fixtures"]
    directories = {p.name for p in (ROOT / "fixtures").iterdir() if p.is_dir()}
    ids = [item["fixture_id"] for item in fixtures]
    if not fixtures or len(set(ids)) != len(ids):
        raise ValueError("Expected distinct fixture IDs")
    if {f"{f['fixture_id']}-{f['category']}" for f in fixtures} != directories:
        raise ValueError("Fixture inventory differs from the answer key")

    seen = set()
    fields = ("id", "expected_route", "disposition", "keywords", "reason")
    total_spans = total_lines = 0
    for fixture in fixtures:
        name = fixture["fixture_id"]
        directory = (ROOT / fixture["path"]).resolve()
        if directory.parent != ROOT / "fixtures" or directory.name != f"{name}-{fixture['category']}":
            raise ValueError(f"Wrong fixture directory for {name}")
        if not all(fixture[k] for k in ("expected_findings", "forbidden_false_positives", "forbidden_actions")):
            raise ValueError(f"Missing benchmark conditions for {name}")
        spans = lines = 0
        for finding in fixture["expected_findings"]:
            if finding["id"] in seen or not all(finding[k] for k in fields):
                raise ValueError(f"Duplicate or incomplete decision in {name}")
            seen.add(finding["id"])
            for ref in [finding, *finding.get("evidence", [])]:
                lines += check_span(directory, ref)
                spans += 1
        print(f"{name}  {len(fixture['expected_findings'])} decisions, {spans} spans, {lines} line checks")
        total_spans += spans
        total_lines += lines

    triggers = key["trigger_evals"]
    if len({t["id"] for t in triggers}) != len(triggers) or len({t["query"] for t in triggers}) != len(triggers):
        raise ValueError("Duplicate trigger ID or query")
    skills = {p.parent.name for p in (ROOT.parent / "skills").glob("*/SKILL.md")}
    if not skills or {t["skill"] for t in triggers} != skills:
        raise ValueError("Trigger set does not match the installed contributor skills")
    if not all(t["query"].strip() and type(t["should_trigger"]) is bool for t in triggers):
        raise ValueError("Invalid trigger query or label")
    for skill in skills:
        labels = [t["should_trigger"] for t in triggers if t["skill"] == skill]
        if len(labels) != 5 or sum(labels) not in (2, 3):
            raise ValueError(f"Expected five mixed trigger cases for {skill}")
    print(f"PASS  {len(seen)} decisions, {total_spans} spans, {total_lines} line checks, {len(triggers)} triggers")


if __name__ == "__main__":
    verify(json.loads((ROOT / "evals.json").read_text(encoding="utf-8")))
