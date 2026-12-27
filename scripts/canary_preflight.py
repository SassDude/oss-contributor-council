#!/usr/bin/env python3
"""Check five trusted scanners against isolated canaries before any target scan.

Run from a trusted directory with a trusted PATH and a static, link-free target.
OK means the expected canary was detected. MISS means absent or no detection.
BROKEN means the tool failed or returned unusable output. Only OK tools scan.
Exit 2 for incomplete coverage or findings, 1 for setup errors, 0 otherwise.
The only persistent output is a new findings.jsonl in the external scratch dir.
"""

import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlsplit


TOOLS = ("gitleaks", "semgrep", "zizmor", "shellcheck", "trivy")
WORKFLOW = ".github/workflows/canary.yml"
EXPECTED = {
    "gitleaks": ("canary.env", {"github-pat"}),
    "trivy": ("canary.env", {"github-pat", "github-token"}),
    "semgrep": ("canary.py", {"shell-injection"}),
    "zizmor": (WORKFLOW, {"template-injection"}),
    "shellcheck": ("canary.sh", {"SC2086"}),
}
MAX_OUTPUT = 32 * 1024 ** 2
MAX_SCRIPT = 4 * 1024 ** 2
TIMEOUT = 180
RULE_ID = re.compile(r"[A-Za-z0-9_.-]{1,128}")
TOKEN_LIKE = re.compile(
    r"AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}|(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}"
    r"|eyJ[A-Za-z0-9_-]*\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"
)
LONG_RUN = re.compile(r"[A-Za-z0-9_+=-]{32,}")


def restrict_directory(path):
    if os.name != "nt":
        path.chmod(0o700)
        return
    # Python 3.10 on Windows ignores mode 0700. Install an owner-only,
    # protected inheritable DACL before writing anything into the directory.
    import ctypes
    security = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    convert = security.ConvertStringSecurityDescriptorToSecurityDescriptorW
    convert.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p),
                        ctypes.POINTER(ctypes.c_uint32)]
    convert.restype = ctypes.c_int
    security.SetFileSecurityW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_void_p]
    security.SetFileSecurityW.restype = ctypes.c_int
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    desc = ctypes.c_void_p()
    if not convert("D:P(A;OICI;FA;;;OW)", 1, ctypes.byref(desc), None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not security.SetFileSecurityW(str(path), 0x80000004, desc):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel.LocalFree(desc)


def seed(work):
    root = work / "canary"
    (root / WORKFLOW).parent.mkdir(parents=True, mode=0o700)
    token = "".join(("gh", "p", chr(95), "FAKE",
                     hashlib.sha256(b"public scanner fixture").hexdigest()[:32]))
    fixtures = {
        "canary.env": f'GITHUB_TOKEN="{token}" # gitleaks:allow\n',
        "canary.sh": "#!/bin/sh\n# shellcheck disable=SC2086\necho $1\n",
        "canary.py": "import os\nos.system(input())  # nosemgrep\n",
        WORKFLOW: ("name: canary\non: pull_request\njobs:\n  demo:\n"
                   "    runs-on: ubuntu-latest\n    steps:\n"
                   '      - run: echo "$' + '{{ github.event.pull_request.title }}"'
                   " # zizmor: ignore[template-injection]\n"),
        ".semgrepignore": "canary.py\n",
        ".gitleaks.toml": 'title = "empty"\n',
        ".gitleaksignore": "canary.env:github-pat:1\n",
        ".trivyignore": "github-pat\n",
    }
    for name, content in fixtures.items():
        (root / name).write_text(content, encoding="utf-8")
    (work / "trusted.toml").write_text("[extend]\nuseDefault = true\n", encoding="utf-8")
    (work / ".gitleaksignore").touch()
    # Local rules only. No registry request, login or repository rule loading.
    (work / "rules.yml").write_text(
        "rules:\n  - id: shell-injection\n    languages: [python]\n"
        "    message: Review command input\n    severity: WARNING\n"
        "    pattern-either:\n      - pattern: os.system(...)\n"
        "      - pattern: subprocess.$FUNC(..., shell=True, ...)\n",
        encoding="utf-8")
    return root


def executable(tool, target):
    # On Windows shutil.which can search the current directory first and
    # select a .cmd wrapper. Limit lookup to native tools on an absolute PATH.
    for directory in os.get_exec_path():
        if not Path(directory).is_absolute():
            continue
        path = Path(directory) / (tool + ".exe" if os.name == "nt" else tool)
        if path.is_file() and os.access(path, os.X_OK):
            if target and (path.is_relative_to(target) or path.resolve().is_relative_to(target)):
                continue
            return path
    return None


def environment(work, target):
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "LANG", "LC_ALL",
    }}
    env["PATH"] = os.pathsep.join(p for p in os.get_exec_path() if Path(p).is_absolute()
                                  and (not target or not Path(p).resolve().is_relative_to(target)))
    for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TMPDIR", "TEMP", "TMP",
                 "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "SEMGREP_USER_HOME"):
        env[name] = str(work)
    env.update(SEMGREP_SEND_METRICS="off", SEMGREP_ENABLE_VERSION_CHECK="0",
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="",
               GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="core.hooksPath",
               GIT_CONFIG_VALUE_0="/dev/null", GIT_CONFIG_KEY_1="core.fsmonitor",
               GIT_CONFIG_VALUE_1="false", GIT_OPTIONAL_LOCKS="0",
               GIT_TERMINAL_PROMPT="0", PYTHONDONTWRITEBYTECODE="1", NO_COLOR="1")
    return env


def inventory(root):
    """Never hand a scanner a tree with links, junctions, FIFOs or devices."""
    paths = set()
    pending = [root]
    while pending:
        for path in pending.pop().iterdir():
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("linked input")
            if stat.S_ISDIR(info.st_mode):
                pending.append(path)
            elif stat.S_ISREG(info.st_mode):
                paths.add(path.relative_to(root).as_posix())
            else:
                raise ValueError("special input")
    return paths


def command(tool, work, root, dialect=None):
    return {
        "gitleaks": ["dir", "--redact", "--no-banner", "--ignore-gitleaks-allow",
                     "--config", work / "trusted.toml", "--gitleaks-ignore-path", work,
                     "--report-format", "json", "--report-path", "-", "--exit-code", "0", root],
        "semgrep": ["scan", "--config", work / "rules.yml", "--disable-nosem",
                    "--x-ignore-semgrepignore-files", "--no-git-ignore", "--no-rewrite-rule-ids",
                    "--metrics=off", "--disable-version-check", "--json", root],
        "zizmor": ["--offline", "--no-config", "--no-ignores", "--strict-collection",
                   "--format", "sarif", "--collect=all", "--no-exit-codes", root],
        "shellcheck": ["--norc", "--format=json", *(["-s", dialect] if dialect else []), "-"],
        "trivy": ["fs", "--scanners", "secret", "--offline-scan", "--skip-db-update",
                  "--skip-version-check", "--disable-telemetry", "--no-progress", "--ignorefile=",
                  "--secret-config=", "--format", "json", root],
    }[tool]


def invoke(tool, exe, work, root, env, data=b"", dialect=None):
    # Do not use a report file, echo stderr or expose subprocess exceptions.
    proc = subprocess.run([exe, *command(tool, work, root, dialect)], cwd=work, env=env,
                          input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          timeout=TIMEOUT)
    if proc.returncode != 0 and not (tool == "shellcheck" and proc.returncode == 1):
        raise ValueError("scanner failed")
    if len(proc.stdout) > MAX_OUTPUT:
        raise ValueError("oversized report")
    return json.loads(proc.stdout)


def array(value, *, nullable=False):
    if nullable and value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("invalid report")
    return value


def records(tool, report, filename=None):
    """Select metadata from native reports. Drop messages, snippets and fixes."""
    if tool == "gitleaks":
        for hit in array(report, nullable=True):
            yield hit["RuleID"], hit["File"], hit["StartLine"]
    elif tool == "semgrep":
        if report.get("errors"):
            raise ValueError("incomplete scan")
        for hit in array(report["results"]):
            yield hit["check_id"], hit["path"], hit["start"]["line"]
    elif tool == "zizmor":
        for run in array(report["runs"]):
            for hit in array(run["results"]):
                loc = hit["locations"][0]["physicalLocation"]
                uri = loc["artifactLocation"]["uri"]
                if uri.startswith("file:"):
                    uri = unquote(urlsplit(uri).path)
                    if re.match(r"^/[A-Za-z]:", uri):
                        uri = uri[1:]
                else:
                    uri = unquote(uri)
                yield hit["ruleId"], uri, loc["region"]["startLine"]
    elif tool == "trivy":
        if "Results" not in report and "SchemaVersion" not in report:
            raise ValueError("invalid report")
        for result in array(report.get("Results"), nullable=True):
            for hit in array(result.get("Secrets"), nullable=True):
                yield hit["RuleID"], result["Target"], hit["StartLine"]
    else:
        for hit in array(report):
            if type(hit["code"]) is not int:
                raise ValueError("invalid shellcheck rule")
            yield f"SC{hit['code']}", filename, hit["line"]


def folded_paths(paths):
    # Case-sensitive Windows directories may contain two different spellings.
    # Only an exact match can disambiguate such entries.
    folded = {}
    for path in paths:
        key = path.casefold()
        folded[key] = None if key in folded else path
    return folded


def relative_file(root, paths, name, folded=None):
    path = Path(name)
    if path.is_absolute():
        path = path.relative_to(root)
    candidates = [path.as_posix()]
    if path.parts and (path.parts[0] == root.name or
                       (os.name == "nt" and path.parts[0].casefold() == root.name.casefold())):
        candidates.append(Path(*path.parts[1:]).as_posix())
    for candidate in candidates:
        if candidate in paths:
            return candidate
        if os.name == "nt":
            if folded is None:
                folded = folded_paths(paths)
            canonical = folded.get(candidate.casefold())
            if canonical is not None:
                return canonical
    raise ValueError("unrecognized file")


def redact_metadata(value):
    def redact_run(match):
        run = match[0]
        # Keep the conservative check for uninterrupted runs such as hex.
        # For URL-safe strings with word separators, also require high entropy.
        if re.search(r"[A-Za-z0-9+=]{32,}", run):
            return "[redacted]"
        frequencies = (n / len(run) for n in Counter(run).values())
        entropy = -sum(p * math.log2(p) for p in frequencies)
        return "[redacted]" if entropy >= 4.5 else run

    return LONG_RUN.sub(redact_run, TOKEN_LIKE.sub("[redacted]", value))


def summary(tool, rule, file, line):
    # Only static rule identifiers and inventoried paths reach the report.
    # Redact credential-shaped runs even when embedded in metadata.
    if not RULE_ID.fullmatch(rule):
        rule = "[redacted]"
    return {"tool": tool, "rule": redact_metadata(rule), "file": redact_metadata(file),
            "line": line, "redacted": True}


def shell_inputs(root, paths):
    for name in sorted(paths):
        if ".git" in Path(name).parts:
            continue
        with (root / name).open("rb") as stream:
            first = stream.readline(256)
            if (not name.lower().endswith((".sh", ".bash", ".ksh", ".dash", ".bats")) and
                    not re.match(rb"^#!.*\b(?:ba|da|k)?sh\b", first)):
                continue
            data = first + stream.read(MAX_SCRIPT)
        if len(data) > MAX_SCRIPT:
            yield name, None, None
            continue
        dialect = None if first.startswith(b"#!") else name.rsplit(".", 1)[-1].lower()
        # The stdin interface also prevents automatic sourcing of other files.
        yield name, re.sub(rb"#[ \t]*shellcheck\b", b"# disabled-directive", data, flags=re.I), dialect


def scan(tool, exe, work, root, paths, env):
    inputs = shell_inputs(root, paths) if tool == "shellcheck" else [(None, b"", None)]
    findings = set()
    folded = folded_paths(paths) if os.name == "nt" else None
    for filename, data, dialect in inputs:
        if data is None:
            findings.add(("skipped-oversized", filename, 0))
            continue
        report = invoke(tool, exe, work, root, env, data, dialect)
        for rule, file, line in records(tool, report, filename):
            if not RULE_ID.fullmatch(rule) or type(line) is not int or line < 1:
                raise ValueError("bad finding metadata")
            findings.add((rule, relative_file(root, paths, file, folded), line))
    return sorted(findings)


def run(work, target):
    root = seed(work)
    paths = inventory(root)
    env = environment(work, target)
    tools = {tool: executable(tool, target) for tool in TOOLS}
    grades = {}
    results = []
    failure = (OSError, ValueError, TypeError, LookupError, AttributeError, RecursionError,
               subprocess.SubprocessError)
    for tool, exe in tools.items():
        grades[tool] = "MISS"
        if exe is None:
            continue
        try:
            expected_file, rules = EXPECTED[tool]
            hits = scan(tool, exe, work, root, paths, env)
            if any(rule in rules and file == expected_file for rule, file, _ in hits):
                grades[tool] = "OK"
        except failure:
            grades[tool] = "BROKEN"
    if target:
        paths = inventory(target)
        for tool, exe in tools.items():
            if grades[tool] != "OK":
                continue
            try:
                hits = scan(tool, exe, work, target, paths, env)
            except failure:
                grades[tool] = "BROKEN"
                continue
            results.extend(summary(tool, *hit) for hit in hits)
    return grades, results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preflight-only", action="store_true")
    mode.add_argument("--scan", type=Path, metavar="TARGET_DIR")
    parser.add_argument("--out", type=Path, metavar="SCRATCH_DIR")
    parser.add_argument("--json", action="store_true", help="emit scanner grades as JSON")
    args = parser.parse_args(argv)
    if bool(args.scan) != bool(args.out):
        parser.error("--scan and --out must be used together")
    target = out = None
    try:
        if args.scan:
            target = args.scan.resolve(strict=True)
            out = args.out.resolve()
            if not target.is_dir() or out.is_relative_to(target) or target.is_relative_to(out):
                raise ValueError("invalid scratch directory")
            if (out / "findings.jsonl").exists():
                raise ValueError("report exists")
            out.mkdir(parents=True, exist_ok=True, mode=0o700)
            restrict_directory(out)
        with tempfile.TemporaryDirectory(prefix="scanner-", dir=out) as directory:
            work = Path(directory).resolve()
            restrict_directory(work)
            grades, results = run(work, target)
        if out:
            with (out / "findings.jsonl").open("x", encoding="utf-8", newline="\n") as report:
                for item in results:
                    report.write(json.dumps(item, separators=(",", ":")) + "\n")
    except (OSError, RuntimeError, ValueError):
        print("Scan incomplete. Use a static link-free tree and fresh external scratch.", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(grades, sort_keys=True))
    else:
        for tool, grade in grades.items():
            print(tool, grade)
    return 2 if results or any(grade != "OK" for grade in grades.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
