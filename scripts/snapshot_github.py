#!/usr/bin/env python3
"""Collect GitHub data using only static GraphQL queries through gh api.

Each collection is an envelope {repo, captured_at, default_branch, head_sha,
kind, included, complete, total_count, omitted_count, items}. The complete
flag describes pagination. The omitted_count includes capped or filtered
nodes and known omissions in nested conversations. Open and closed-unmerged
PRs each use --pr-limit, ordered by last update. Open issues use --issue-limit.
Optional collections and nested conversations are fully paged. A partial
list can contain targets with complete conversations. Disabled collections
have included=false. An API error aborts the run before publication.
Check the exit status before reuse.
Treat all text and URLs in the snapshot as untrusted data.
"""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


class SnapshotError(RuntimeError):
    """The API cannot supply a trustworthy snapshot."""


def run_gh(argv):
    try:
        result = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=90, check=False,
                                env={**os.environ, "GH_PROMPT_DISABLED": "1"})
    except FileNotFoundError:
        raise SnapshotError("Install GitHub CLI (gh) and authenticate first.") from None
    except subprocess.TimeoutExpired:
        raise SnapshotError("GitHub request timed out.") from None
    if result.returncode:
        detail = (result.stderr + result.stdout).lower()
        if b"rate limit" in detail or b"rate_limited" in detail:
            raise SnapshotError("GitHub rate limit reached. Retry after reset.")
        raise SnapshotError(f"gh api failed (exit {result.returncode}). Check gh auth status and repository access.")
    try:
        return json.loads(result.stdout)
    except (ValueError, UnicodeError):
        raise SnapshotError("gh api returned invalid JSON.") from None


# Only these fields and connections enter a query. IDs and cursors are JSON
# string literals, never evaluated as query text, CLI options or file paths.
COMMENT = "id url body createdAt updatedAt author { login __typename }"
TARGET = COMMENT + " number title locked"
FIELDS = {
    "Issue": TARGET + " state",
    "PullRequest": TARGET + " state head_sha: headRefOid baseRefName isDraft",
    "IssueComment": COMMENT,
    "PullRequestReview": COMMENT + " state",
    "PullRequestReviewThread": "id path line startLine originalLine originalStartLine isResolved isOutdated",
    "PullRequestReviewComment": COMMENT,
    "Discussion": TARGET + " closed",
    "DiscussionComment": COMMENT,
    "Reply": COMMENT,
    "Release": "id url name tagName publishedAt description isPrerelease isDraft",
}
# (GraphQL connection name, child node type, initial page size)
CHILDREN = {
    "Issue": [("comments", "IssueComment", 20)],
    "PullRequest": [
        ("comments", "IssueComment", 20),
        ("reviews", "PullRequestReview", 10),
        ("reviewThreads", "PullRequestReviewThread", 10),
    ],
    "PullRequestReviewThread": [("comments", "PullRequestReviewComment", 5)],
    "Discussion": [("comments", "DiscussionComment", 10)],
    "DiscussionComment": [("replies", "Reply", 5)],
}
UPDATED = "orderBy:{field:UPDATED_AT,direction:DESC}"
COLLECTIONS = {
    "issues": ("issues", "Issue", "states:[OPEN]," + UPDATED),
    "prs": ("pullRequests", "PullRequest", "states:[OPEN]," + UPDATED),
    "closed_unmerged_prs": ("pullRequests", "PullRequest", "states:[CLOSED]," + UPDATED),
    "discussions": ("discussions", "Discussion", ""),
    "releases": ("releases", "Release", ""),
}


def connection(field, kind, size, after=None, filters=""):
    args = [f"first:{size}"]
    if after is not None:
        args.append("after:" + json.dumps(after))
    if filters:
        args.append(filters)
    return (f"{field}({','.join(args)}) {{ totalCount pageInfo {{ hasNextPage endCursor }} "
            f"nodes {{ {selection(kind)} }} }}")


def selection(kind):
    children = [connection(*child) for child in CHILDREN.get(kind, ())]
    return " ".join([FIELDS[kind], *children])


def required(obj, key, expected):
    if not isinstance(obj, dict) or type(obj.get(key)) is not expected:
        raise SnapshotError(f"Missing or malformed GitHub field {key!r}.")
    return obj[key]


class GitHub:
    """runner(argv) returns decoded GraphQL JSON. No shell or write operations."""

    def __init__(self, repo, runner=run_gh):
        if not isinstance(repo, str) or not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo):
            raise ValueError("Expected --repo OWNER/REPO.")
        owner, name = repo.split("/")
        self.root = f'repository(owner:"{owner}",name:"{name}")'
        self.repo = repo
        self.runner = runner
        self.rate = {}

    def _read(self, fields, *, node_id=None):
        if self.rate.get("remaining") == 0:
            raise SnapshotError(f"GitHub rate limit exhausted. Reset at {self.rate.get('resetAt', 'unknown')}.")
        root = self.root if node_id is None else f"node(id:{json.dumps(node_id)})"
        query = f"query {{ {root} {{ {fields} }} rateLimit {{ remaining resetAt }} }}"
        result = self.runner(["gh", "api", "graphql", "-f", "query=" + query])
        if isinstance(result, dict) and result.get("errors"):
            if "rate_limit" in str(result["errors"]).lower():
                raise SnapshotError("GitHub rate limit reached. Retry after reset.")
            raise SnapshotError("GitHub GraphQL error. Check permissions and repository availability.")
        data = required(result, "data", dict)
        self.rate = required(data, "rateLimit", dict)
        required(self.rate, "remaining", int)
        return required(data, "repository" if node_id is None else "node", dict)

    def metadata(self):
        data = self._read("defaultBranchRef { name target { oid } } hasDiscussionsEnabled")
        branch = required(data, "defaultBranchRef", dict)
        return {
            "repo": self.repo,
            "captured_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "default_branch": required(branch, "name", str),
            "head_sha": required(required(branch, "target", dict), "oid", str),
            "discussions_enabled": required(data, "hasDiscussionsEnabled", bool),
        }

    def _pages(self, first, more, kind, limit=None):
        total = required(first, "totalCount", int)
        cursors, seen = set(), set()
        null_count = 0
        rows = []
        page = first
        while True:
            if required(page, "totalCount", int) != total:
                raise SnapshotError("Collection changed during pagination. Retry.")
            for item in required(page, "nodes", list):
                if item is None:
                    null_count += 1
                    continue
                uid = required(item, "id", str)
                if uid in seen:
                    raise SnapshotError("Duplicate node during pagination. Retry.")
                seen.add(uid)
                rows.append(item)
            info = required(page, "pageInfo", dict)
            has_next = required(info, "hasNextPage", bool)
            if len(rows) > total or (has_next and len(rows) == total):
                raise SnapshotError("Pagination count mismatch. Retry.")
            if not has_next:
                break
            cursor = required(info, "endCursor", str)
            if not cursor or cursor in cursors or not page["nodes"]:
                raise SnapshotError("GitHub cursor stopped advancing.")
            if limit is not None and len(rows) >= limit:
                break
            cursors.add(cursor)
            page = more(cursor, len(rows))

        # Null placeholders can already be included in totalCount.
        omitted = max(null_count, total - len(rows))
        items = [self._hydrate(row, kind) for row in rows]
        omitted += sum(item.get("omitted_count", 0) for item in items)
        return items, total, omitted

    def _hydrate(self, item, kind):
        required(item, "id", str)
        if kind not in ("PullRequestReviewThread", "Release"):
            required(item, "body", str)
            required(item, "url", str)
        if kind in ("Issue", "PullRequest"):
            required(item, "number", int)
            required(item, "state", str)
            required(item, "locked", bool)
        if kind == "PullRequest":
            # A closed PR may refer to a deleted fork. Missing fields still fail.
            if item["state"] == "OPEN" or "head_sha" not in item or item["head_sha"] is not None:
                required(item, "head_sha", str)
        omitted = 0
        for field, child, _ in CHILDREN.get(kind, ()):
            def more(cursor, count):
                query = connection(field, child, 50, cursor)
                node = self._read(f"... on {kind} {{ {query} }}", node_id=item["id"])
                return required(node, field, dict)

            item[field], _, missing = self._pages(required(item, field, dict), more, child)
            omitted += missing
        if kind in CHILDREN:
            item["omitted_count"] = omitted
            item["comments_complete"] = omitted == 0
        return item

    def collection(self, name, limit=None):
        field, kind, filters = COLLECTIONS[name]

        def fetch(cursor, count):
            size = min(20, limit - count) if limit is not None else 20
            result = self._read(connection(field, kind, size, cursor, filters))
            return required(result, field, dict)

        rows, total, omitted = self._pages(fetch(None, 0), fetch, kind, limit)
        return {
            "included": True, "complete": len(rows) == total and omitted == 0,
            "total_count": total, "omitted_count": omitted, "items": rows,
        }

    def target(self, target_type, number):
        """Read exactly one live target and all its conversations."""
        if type(number) is not int or number <= 0 or target_type not in ("pr", "issue"):
            raise ValueError("Invalid GitHub target.")
        field, kind = ("pullRequest", "PullRequest") if target_type == "pr" else ("issue", "Issue")
        data = self._read(f"{field}(number:{number}) {{ {selection(kind)} }}")
        item = required(data, field, dict)
        if required(item, "number", int) != number:
            raise SnapshotError("GitHub returned the wrong target.")
        return self._hydrate(item, kind)


def snapshot(repo, out, pr_limit=30, issue_limit=60, include_discussions=False,
             include_releases=False, runner=run_gh):
    if min(pr_limit, issue_limit) <= 0:
        raise ValueError("Limits must be positive.")
    api = GitHub(repo, runner)
    meta = api.metadata()
    limits = {"issues": issue_limit, "prs": pr_limit, "closed_unmerged_prs": pr_limit}
    include = {"discussions": include_discussions and meta["discussions_enabled"],
               "releases": include_releases}
    manifest = {**meta, "collections": {}}
    destination = Path(out) / "snapshots"
    destination.mkdir(parents=True, exist_ok=True)
    if destination.is_symlink() or destination.resolve().parent != Path(out).resolve():
        raise ValueError("Refusing redirected snapshots directory.")

    # Stage complete JSON before replacing any prior collection. Publish the
    # manifest last so readers can reject mixed generations after interruption.
    with tempfile.TemporaryDirectory(dir=destination) as tmp:
        for name in COLLECTIONS:
            if include.get(name, True):
                data = api.collection(name, limits.get(name))
            else:
                data = {"included": False, "complete": False, "total_count": None,
                        "omitted_count": None, "items": []}
            manifest["collections"][name] = {
                "count": len(data["items"]), **{k: v for k, v in data.items() if k != "items"}}
            _save(Path(tmp) / f"{name}.json", {**meta, "kind": name, **data})
        manifest["complete"] = all(c["complete"] for c in manifest["collections"].values() if c["included"])
        manifest["rate_limit"] = api.rate
        _save(Path(tmp) / "manifest.json", manifest)
        for name in (*COLLECTIONS, "manifest"):
            filename = f"{name}.json"
            (Path(tmp) / filename).replace(destination / filename)
    return manifest


def _save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pr-limit", type=int, default=30)
    parser.add_argument("--issue-limit", type=int, default=60)
    parser.add_argument("--include-discussions", action="store_true")
    parser.add_argument("--include-releases", action="store_true")
    args = parser.parse_args(argv)
    try:
        manifest = snapshot(**vars(args))
    except (OSError, ValueError, SnapshotError) as exc:
        parser.error(str(exc))
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
