#!/usr/bin/env python3
"""Screen drafts for human approval. POST is a verdict only. Nothing is sent.

--drafts accepts a list or {"drafts": [...]} containing objects such as
{"target_type":"pr","number":17,"expected_head_sha":"<full SHA>",
 "claim_key":"unclosed response stream","referenced_numbers":[21],
 "file_lines":["src/client.py:42-45",{"path":"a.py","line":2}],
 "draft_text":"Close the response stream on timeout."}
Use target_type "issue" for issues (no SHA required). The snapshot may be a
snapshots directory, manifest, individual collection, or combined object
{repo, prs:[...], issues:[...]}. Use --live-check to read each distinct
target once from GitHub, including comments added since the snapshot.

The overlap threshold is the fraction of distinct meaningful claim or draft
words present in one existing entry. References and overlapping source line
ranges are independent vetoes. Resolved and outdated threads still count.
JSON output is an ordered list. An absent match_url means no existing URL
applies. Invalid or incomplete evidence cannot result in POST.
"""

import argparse
import json
from pathlib import Path
import re
import sys
import unicodedata

if __package__:
    from .snapshot_github import GitHub, SnapshotError
else:
    from snapshot_github import GitHub, SnapshotError


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def load_snapshot(path):
    path = Path(path)
    if path.is_dir():
        if (path / "snapshots" / "manifest.json").is_file():
            path /= "snapshots"
        path /= "manifest.json"
    data = read_json(path)
    if not isinstance(data, dict):
        raise ValueError("Expected a snapshot JSON object.")
    names = {"issues": "issue", "prs": "pr", "closed_unmerged_prs": "pr"}
    index = {}
    for name, kind in names.items():
        if "collections" in data:
            group = read_json(path.with_name(name + ".json"))
            if not isinstance(group, dict) or group.get("kind") != name or any(
                    group.get(key) != data.get(key) for key in ("captured_at", "repo", "head_sha")):
                raise ValueError("Mixed snapshot generations. Recapture the snapshot.")
        elif data.get("kind") == name:
            group = data
        else:
            group = data.get(name, [])
        complete = data.get("complete", True)
        if isinstance(group, dict):
            complete = group.get("complete", complete)
            group = group.get("items")
        if not isinstance(group, list):
            raise ValueError(f"Expected a list of {name}.")
        for item in group:
            if not isinstance(item, dict) or type(item.get("number")) is not int:
                raise ValueError(f"Invalid target in {name}.")
            key = kind, item["number"]
            if key in index:
                raise ValueError("Ambiguous target in snapshot.")
            index[key] = {"comments_complete": item.get("complete", complete), **item}
    return data.get("repo"), index


STOP = set("a an and are as at be by can for from in is it of on or that the this to was with you".split())


def tokens(text):
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return set(re.findall(r"[^\W_]+", text.casefold())) - STOP


POINTER = re.compile(r"(?:(?<![\w.-])(?P<slug>[\w.-]+/[\w.-]+)#|(?<![\w./\\#&])#|"
                     r"https?://github\.com/(?P<repo>[\w.-]+/[\w.-]+)/(?:issues|pull)/|"
                     r"\bGH-)(?P<num>[1-9]\d*)\b", re.I)
CSS_PROPERTY = re.compile(r"(?:--[\w-]+|\b(?:[\w-]*color|background|border|outline|fill|stroke|box-shadow))"
                          r"\s*:[^;{}\n]*$", re.I)
# Capture the repository path after any blob prefix. A separator or file
# extension distinguishes source references from tags such as python:3.12.
LOCATION = re.compile(
    r"(?<![\w./\\@+-])(?:https?://github\.com/[\w.-]+/[\w.-]+/blob/[^/\s]+/)?"
    r"(?=[\w.@+-]*[/\\]|[\w.@+-]*\.[\w-]+[:#])(?P<path>[\w./\\@+-]+)"
    r"[:#]L?(?P<start>\d+)(?:-L?(?P<end>\d+)|:\d+)?")


def pointers(text, repo):
    result = set()
    for match in POINTER.finditer(text):
        # Numeric CSS colors and genuine issue references can both look like #123.
        if (match[0].startswith("#") and len(match["num"]) in (3, 4, 6, 8)
                and CSS_PROPERTY.search(text, 0, match.start())):
            continue
        slug = match["repo"] or match["slug"]
        if not slug or not repo or slug.casefold() == repo.casefold():
            result.add(int(match["num"]))
    return result


def location(path, start, end):
    if not isinstance(path, str) or not path or type(start) is not int or type(end) is not int or not 0 < start <= end:
        raise ValueError("Invalid file line.")
    return path.replace("\\", "/").removeprefix("./"), start, end


def parse_location(value):
    if isinstance(value, dict):
        def line(*keys, default=None):
            return next((value[k] for k in keys if value.get(k) is not None), default)

        end = line("end_line", "line_end", "line")
        if end is None:
            end = value.get("originalLine")
            start = line("originalStartLine", default=end)
        else:
            start = line("start_line", "line_start", "startLine", default=end)
        return location(value.get("path", value.get("file")), start, end)
    match = LOCATION.fullmatch(value)
    if not match:
        raise ValueError("Invalid file line.")
    return location(match["path"], int(match["start"]), int(match["end"] or match["start"]))


def locations(text):
    for match in LOCATION.finditer(text):
        try:
            yield parse_location(match[0])
        except ValueError:
            continue  # A malformed range in prose is not a file reference.


def bot(entry):
    author = entry.get("author") or entry.get("user") or {}
    if isinstance(author, dict):
        if author.get("__typename", author.get("type")) == "Bot":
            return True
        author = author.get("login") or ""
    login = str(author).casefold()
    return login.endswith("[bot]") or login in {"coderabbit", "coderabbitai", "copilot"} or entry.get("is_bot") is True


def entries(item, inherited=None):
    """Flatten canonical arrays and GraphQL connections without losing thread coordinates."""
    if item.get("complete") is False or item.get("comments_complete") is False:
        raise ValueError("Partial conversation.")
    source = item if item.get("path") and (item.get("line") or item.get("originalLine")) else inherited
    if "body" in item:
        if not isinstance(item["body"], str):
            raise ValueError("Missing body.")
        yield item, source
    for field in ("comments", "issue_comments", "reviews", "review_threads", "reviewThreads",
                  "review_comments", "inline_comments", "replies"):
        if field not in item:
            continue
        children = item[field]
        if isinstance(children, dict):
            if (children.get("complete") is False or children.get("pageInfo", {}).get("hasNextPage")
                    or ("totalCount" in children and children["totalCount"] != len(children.get("nodes", [])))):
                raise ValueError("Partial conversation.")
            children = children.get("nodes")
        if not isinstance(children, list):
            raise ValueError("Invalid conversation.")
        for child in children:
            if not isinstance(child, dict) or ("body" not in child and "comments" not in child):
                raise ValueError("Invalid comment.")
            yield from entries(child, source)


def references(item):
    refs = set()
    for number in item.get("referenced_numbers", []):
        if not re.fullmatch(r"#?[1-9]\d*", str(number)):
            raise ValueError("Invalid referenced number.")
        refs.add(int(str(number).lstrip("#")))
    return refs


def duplicate(draft, records, repo, threshold, target_number):
    text = draft["draft_text"]
    refs = references(draft) | pointers(text, repo)
    refs.discard(target_number)
    lines = [parse_location(v) for v in draft.get("file_lines", [])] + list(locations(text))
    claims = [tokens(draft.get("claim_key", "")), tokens(text)]
    if not (refs or lines or any(claims)):
        raise ValueError("Empty claim.")
    for entry, source in records:
        body = entry["body"]
        prior = set(locations(body))
        prior.update(parse_location(value) for value in entry.get("file_lines", []))
        if source:
            prior.add(parse_location(source))
        words = tokens(body + " " + entry.get("claim_key", ""))
        if refs & (pointers(body, repo) | references(entry)):
            reason = "DUPLICATE_POINTER"
        elif any(p == q and a <= d and c <= b for p, a, b in lines for q, c, d in prior):
            reason = "DUPLICATE_FILE_LINE"
        elif any(claim and len(words & claim) / len(claim) >= threshold for claim in claims):
            reason = "BOT_ALREADY_COVERED" if bot(entry) else "DUPLICATE_CLAIM"
        else:
            continue
        return reason, entry.get("url") or entry.get("html_url")
    return None


def check(drafts, repo, index, *, threshold=0.8, live=None):
    if not 0 < threshold <= 1:
        raise ValueError("Overlap threshold must be in (0, 1].")
    results, refreshed, accepted = [], {}, {}
    for draft in drafts:
        if not isinstance(draft, dict):
            raise ValueError("Draft must be a JSON object.")
        kind, number = key = (draft.get("target_type"), draft.get("number"))

        def verdict(reason, url=None):
            results.append({"target_type": kind, "number": number,
                            "disposition": "POST" if reason == "NEW" else "SKIP",
                            "reason": reason, "match_url": url})

        if kind not in ("pr", "issue") or type(number) is not int or number <= 0:
            verdict("INVALID_TARGET")
            continue
        if live is not None:
            if key not in refreshed:
                try:
                    refreshed[key] = live.target(kind, number)
                except (SnapshotError, OSError, ValueError):
                    refreshed[key] = None
            target = refreshed[key]
        else:
            target = index.get(key)
        if not target:
            verdict("LIVE_CHECK_FAILED" if live is not None else "TARGET_NOT_FOUND")
            continue
        url = target.get("url") or target.get("html_url")
        state = str(target.get("state", "")).upper()
        if state != "OPEN":
            verdict("CLOSED" if state in ("CLOSED", "MERGED") else "INCOMPLETE_SNAPSHOT", url)
            continue
        if target.get("locked") is not False:
            verdict("LOCKED" if target.get("locked") is True else "INCOMPLETE_SNAPSHOT", url)
            continue
        if kind == "pr":
            head = target.get("head_sha") or target.get("headRefOid")
            if not isinstance(head, str) or not head or draft.get("expected_head_sha") != head:
                verdict("STALE_HEAD", url)
                continue
        if (target.get("comments_complete", True) is not True or "body" not in target
                or not ("comments" in target or "issue_comments" in target)
                or (kind == "pr" and ("reviews" not in target or not any(
                    k in target for k in ("reviewThreads", "review_threads", "review_comments", "inline_comments"))))):
            verdict("INCOMPLETE_SNAPSHOT", url)
            continue
        try:
            records = list(entries(target))
        except (AttributeError, TypeError, ValueError):
            verdict("INCOMPLETE_SNAPSHOT", url)
            continue
        try:
            if (not isinstance(draft.get("draft_text"), str) or not draft["draft_text"].strip()
                    or not isinstance(draft.get("claim_key", ""), str)
                    or not isinstance(draft.get("referenced_numbers", []), list)
                    or not isinstance(draft.get("file_lines", []), list)):
                raise ValueError("Invalid draft.")
            match = duplicate(draft, records, repo, threshold, number)
            repeated = not match and duplicate(draft, accepted.get(key, []), repo, threshold, number)
        except (TypeError, ValueError):
            verdict("INVALID_DRAFT")
            continue
        if match:
            verdict(*match)
        elif repeated:
            verdict("DUPLICATE_DRAFT")
        else:
            verdict("NEW")
            accepted.setdefault(key, []).append(({**draft, "body": draft["draft_text"]}, None))
    return results


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drafts", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--live-check", action="store_true")
    parser.add_argument("--overlap-threshold", "--threshold", type=float, default=0.8)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        drafts = read_json(args.drafts)
        if isinstance(drafts, dict):
            drafts = drafts.get("drafts")
        if not isinstance(drafts, list):
            raise ValueError("Expected an array of drafts.")
        repo, index = load_snapshot(args.snapshot)
        results = check(drafts, repo, index, threshold=args.overlap_threshold,
                        live=GitHub(repo) if args.live_check else None)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for row in results:
            print(f"{row['target_type']} #{row['number']} {row['disposition']}: "
                  f"{row['reason']} {row['match_url'] or ''}".rstrip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
