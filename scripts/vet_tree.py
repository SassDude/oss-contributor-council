#!/usr/bin/env python3
"""Inventory execution triggers and scanner suppressions in a static checkout.

No Git commands, config includes, ignore files or symlinks are followed. Use an
immutable snapshot so another writer cannot swap paths during inspection.
Exit 0 for clean, 2 for findings, 1 for usage or incomplete inspection.
"""

import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys


TRIGGERS = (".claude/settings.json", ".claude/settings.local.json",
            ".mcp.json", ".vscode/tasks.json", ".envrc", ".gitmodules")
SUPPRESSIONS = {".gitleaksignore", ".gitleaks.toml", ".semgrepignore",
                ".trivyignore", ".trivyignore.yaml", ".trivyignore.yml"}
MARKERS = re.compile(rb"\bnosem(?:grep)?\b|#[ \t]*nosec\b|\bgitleaks:allow\b", re.I)
KEYS = {
    "core": {"hookspath": "hooksPath", "fsmonitor": "fsmonitor", "sshcommand": "sshCommand",
             "pager": "pager", "editor": "editor", "askpass": "askPass", "gitproxy": "gitProxy"},
    "filter": {"clean": "clean", "smudge": "smudge", "process": "process"},
    "diff": {"textconv": "textconv", "command": "command", "external": "external"},
    "credential": {"helper": "helper"},
    "merge": {"driver": "driver"},
    "gpg": {"program": "program"},
    "include": {"path": "path"},
    "includeif": {"path": "path"},
}
SECTION = re.compile(r"\[([A-Za-z0-9-]+)(?:\.[^\]]*|\s+\"(?:\\.|[^\"\\])*\")?\]\s*")
MAX_LINE = 2 ** 20
MAX_METADATA = 8 * 2 ** 20


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: {message}\n")


def continuation(value, quoted=False):
    """Return the quote state carried to the next line, or None if complete."""
    if not value.endswith("\\"):
        return None
    escaped = False
    for char in value:
        if escaped:
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == '"':
            quoted = not quoted
        elif not quoted and char in "#;":
            return None
    return quoted if escaped else None


def git_keys(data):
    # Read section and variable names only. Handles repeated sections, the
    # legacy [section.subsection] spelling and quoted, escaped subsections.
    section = ""
    quoted = None
    for number, line in enumerate(data.decode("utf-8-sig", "replace").split("\n"), 1):
        line = line.removesuffix("\r")
        if quoted is not None:
            quoted = continuation(line, quoted)
            continue
        line = line.lstrip(" \t\r")
        pos = 0
        while line.startswith("[", pos):
            match = SECTION.match(line, pos)
            if not match:
                yield "unparsed-git-section", number
                section = ""
                break
            section = match[1].lower()
            pos = match.end()
        line = line[pos:]
        key = re.match(r"([a-zA-Z][a-zA-Z0-9-]*)(?=[\s=#;]|$)", line)
        if key:
            value = line[key.end():].lstrip()
            if value.startswith("="):
                quoted = continuation(value)
            name = KEYS.get(section, {}).get(key[1].lower())
            if name:
                driver = section in ("filter", "merge") or (section == "diff" and name != "external")
                prefix = section + (".*" if driver else "")
                yield prefix + "." + name, number


def inspect_file(path, metadata):
    with path.open("rb") as stream:
        if metadata:
            data = stream.read(MAX_METADATA + 1)
            if len(data) > MAX_METADATA:
                raise OSError("metadata limit exceeded")
            if metadata == "git":
                yield from git_keys(data)
            else:
                try:
                    package = json.loads(data)
                    scripts = package.get("scripts", {})
                    if not isinstance(scripts, dict):
                        raise ValueError
                except (ValueError, AttributeError, RecursionError):
                    yield "invalid-package-json", 1
                else:
                    for name in ("preinstall", "install", "postinstall", "prepare"):
                        if name in scripts:
                            yield "scripts." + name, 1
            stream.seek(0)
        # Bound allocations even for large binaries or minified single lines.
        # Carry the end of the preceding block across reads for split markers.
        number = 1
        tail = b""
        while chunk := stream.readline(MAX_LINE):
            line = tail + chunk
            for match in MARKERS.finditer(line):
                if match.end() > len(tail):
                    marker = match[0].lower()
                    yield "#nosec" if marker.startswith(b"#") else marker.decode("ascii"), number
            if chunk.endswith(b"\n"):
                number += 1
                tail = b""
            else:
                tail = line[-64:]


def contained_link(root, path, links):
    """Resolve only inventoried link text, including '..' after a directory link."""
    current = path.parent
    remaining = [path.name]
    hops = 0
    while remaining:
        part = remaining.pop()
        if part == "..":
            if current == root:
                return False
            current = current.parent
            continue
        candidate = current / part
        if candidate not in links:
            current = candidate
            continue
        hops += 1
        target = links[candidate]
        if hops > 40 or target is None:
            return False
        if os.name == "nt" and target.startswith("\\\\?\\"):
            target = target[4:]
            if target.upper().startswith("UNC\\"):
                return False
        dest = Path(target)
        if dest.anchor:
            if not dest.is_relative_to(root):
                return False
            dest = dest.relative_to(root)
            current = root
        remaining.extend(reversed(dest.parts))
    return True


def inspect(root):
    if not root.is_dir():
        raise NotADirectoryError
    findings = set()
    pending = [(root, root.name.lower() == ".git", False)]
    links = {}
    while pending:
        folder, in_git, in_hooks = pending.pop()
        with os.scandir(folder) as entries:
            for entry in entries:
                name = entry.name.lower()
                path = Path(entry.path)
                rel = path.relative_to(root).as_posix()
                info = entry.stat(follow_symlinks=False)
                if any(("/" + rel.lower()).endswith("/" + item) for item in TRIGGERS):
                    findings.add((rel, 0, "execution-file" if name != ".gitmodules" else "submodules"))
                if name in SUPPRESSIONS:
                    findings.add((rel, 0, "suppression-file"))
                metadata = "package" if name == "package.json" else None
                if in_git and name in {"config", "config.worktree"}:
                    metadata = "git"
                hooks = in_hooks or (in_git and name == "hooks")
                if stat.S_ISLNK(info.st_mode):
                    links[path] = os.readlink(path)
                    if metadata or hooks or name in {".git", ".vscode", ".claude"}:
                        findings.add((rel, 0, "linked-metadata"))
                elif getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    links[path] = None
                    findings.add((rel, 0, "reparse-point"))
                elif stat.S_ISDIR(info.st_mode):
                    if metadata:
                        findings.add((rel, 0, "invalid-metadata"))
                    pending.append((path, in_git or name == ".git", hooks))
                elif name == ".git":
                    findings.add((rel, 0, "external-git-directory"))
                elif stat.S_ISREG(info.st_mode):
                    if in_hooks and not entry.name.endswith(".sample"):
                        findings.add((rel, 0, "git-hook"))
                    if name == ".env" or name.startswith(".env."):
                        findings.add((rel, 0, "env-file"))
                        continue
                    if name == ".envrc" or in_hooks or (in_git and metadata != "git"):
                        continue
                    for rule, line in inspect_file(path, metadata):
                        findings.add((rel, line, rule))
                else:
                    findings.add((rel, 0, "special-file"))
    for path, target in links.items():
        if target is not None and not contained_link(root, path, links):
            findings.add((path.relative_to(root).as_posix(), 0, "escaping-symlink"))
    return [{"file": path, "line": line, "rule": rule} for path, line, rule in sorted(findings)]


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("target", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--json", action="store_true")
    mode.add_argument("--markdown", action="store_true", help="Markdown report (default)")
    args = parser.parse_args(argv)
    try:
        findings = inspect(args.target.resolve(strict=True))
    except (OSError, RuntimeError, ValueError):
        print("Tree inspection incomplete. Check the path, permissions and metadata size.", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"ok": not findings, "findings": findings}, sort_keys=True))
    else:
        print(f"## Tree inspection ({len(findings)} findings)\n")
        for item in findings:
            path = json.dumps(item["file"]).replace(chr(96), "\\u0060")
            line = f":{item['line']}" if item["line"] else ""
            print(f"- `{path}{line}` `{item['rule']}`")
    return 2 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
