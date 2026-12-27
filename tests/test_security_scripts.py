"""Read-only safety and integration checks. No network, credentials or pip."""

from contextlib import redirect_stderr, redirect_stdout
import base64
import ctypes
import gzip
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, call, patch


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
GIT = ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false"]


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


canary = load("canary_preflight")
release = load("verify_release")
vet = load("vet_tree")


class Scratch(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="cli test ")
        self.addCleanup(work.cleanup)
        self.base = Path(work.name).resolve()
        self.tree = self.base / "target"
        self.tree.mkdir()
        self.out = self.base / "scratch"

    def put(self, name, body=""):
        path = self.tree / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(body, encoding="utf-8")
        return path

    def cli(self, script, *args, status=0, env=None):
        proc = subprocess.run([sys.executable, "-I", "-B", SCRIPTS / (script + ".py"), *args],
                              cwd=self.base, capture_output=True, encoding="utf-8", timeout=60, env=env)
        self.assertEqual(proc.returncode, status, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        return proc

    def linked(self, name, target):
        try:
            (self.tree / name).symlink_to(target, target_is_directory=target.is_dir())
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("Windows requires permission to create symbolic links")
            raise


class TreeTests(Scratch):
    def check(self, status):
        return json.loads(self.cli("vet_tree", self.tree, "--json", status=status).stdout)

    def test_clean_ignored_files_and_usage(self):
        self.put(".git/config", "[core]\n  bare = false\n")
        self.put("package.json", '{"scripts":{"test":"ignored"}}')
        self.put("safe", "nothing here\n")
        self.assertEqual(self.check(0), {"ok": True, "findings": []})
        self.cli("vet_tree", status=1)
        self.cli("vet_tree", self.tree / "absent", status=1)
        self.cli("vet_tree", self.tree, "--markdown", "--json", status=1)

    def test_git_config_traps_and_includes_are_inert(self):
        self.put(".git/config", """
[Core]
hooksPath=do-not-run
    fsMonitor = do-not-run
[core]
sshCommand = do-not-run
[filter "m.y driver"]
Clean = do-not-run
smudge = do-not-run
[diff.tests]
textconv = do-not-run
[includeIf "gitdir:other"]
path = ../private
""")
        self.put(".git/config.worktree", '[filter "another"]\nprocess = do-not-run\n')
        self.put(".git/objects/unused", "#nosec")
        report = self.check(2)
        self.assertNotIn("do-not-run", str(report))
        self.assertEqual({r["rule"] for r in report["findings"]},
                         {"core.hooksPath", "core.fsmonitor", "core.sshCommand",
                          "filter.*.clean", "filter.*.smudge", "diff.*.textconv",
                          "includeif.path", "filter.*.process"})

    def test_git_continuations_and_chained_sections(self):
        cases = [
            ("[core]\nbare = false \\\n[safe]\nhooksPath = ignored", 4),
            ('[core]\r\nflag = "a # \\\r\n[safe] \\\r\nend"\r\nhooksPath=x', 5),
            ("[safe]\nvalue = x # comment \\\n[core]\nhooksPath=x", 4),
            ("[safe]\nvalue = x \\\\\n[core]\nhooksPath=x", 4),
            ("[foo][core]\nhooksPath=x", 2),
            ('[foo "a"] [core] hooksPath=x', 1),
        ]
        for text, line in cases:
            with self.subTest(text=text):
                self.assertEqual(list(vet.git_keys(text.encode())), [("core.hooksPath", line)])
        self.assertEqual(list(vet.git_keys(b"[safe]\nflag = a \\\n[core]\nhooksPath=x")), [])
        self.assertEqual(list(vet.git_keys(b"[foo][unclosed")), [("unparsed-git-section", 1)])

    def test_git_hooks_nested_configs_and_command_keys(self):
        self.put(".git/hooks/pre-commit.sample", "ignored")
        self.put(".git/hooks/post-checkout")
        self.put("nested/.git/hooks/helpers/run")
        self.put(".git/modules/group/sub/config", "[core]\nhooksPath=x\n")
        self.put(".git/worktrees/one/config.worktree", "[core]\nfsmonitor=x\n")
        self.put(".git/config", "[core]\npager=x\neditor=x\naskPass=x\ngitProxy=x\n"
                 "[diff]\nexternal=x\n[credential]\nhelper=x\n"
                 '[merge "custom"]\ndriver=x\n[gpg]\nprogram=x\n')
        rows = self.check(2)["findings"]
        self.assertEqual({(r["file"], r["rule"]) for r in rows if r["file"] != ".git/config"},
                         {(".git/hooks/post-checkout", "git-hook"),
                          ("nested/.git/hooks/helpers/run", "git-hook"),
                          (".git/modules/group/sub/config", "core.hooksPath"),
                          (".git/worktrees/one/config.worktree", "core.fsmonitor")})
        self.assertEqual({r["rule"] for r in rows if r["file"] == ".git/config"},
                         {"core.pager", "core.editor", "core.askPass", "core.gitProxy",
                          "diff.external", "credential.helper", "merge.*.driver", "gpg.program"})

    def test_internal_hooks_symlink_is_flagged(self):
        (self.tree / ".git").mkdir()
        hooks = self.tree / "custom"
        hooks.mkdir()
        self.linked(".git/hooks", hooks)
        self.assertEqual(self.check(2)["findings"],
                         [{"file": ".git/hooks", "rule": "linked-metadata", "line": 0}])

    def test_env_files_are_metadata_only(self):
        names = (".env", "nested/.env.local", ".ENV.production")
        for name in (*names, ".envrc"):
            self.put(name, "#nosec")
        with patch.object(Path, "open", side_effect=AssertionError("read an env file")):
            rows = vet.inspect(self.tree)
        self.assertEqual({(r["file"], r["rule"], r["line"]) for r in rows},
                         {(n, "env-file", 0) for n in names} | {(".envrc", "execution-file", 0)})

    def test_all_triggers_and_suppressions_are_deterministic(self):
        names = [".gitmodules", ".envrc", ".vscode/tasks.json", "nested/.claude/settings.json",
                 ".mcp.json", ".gitleaksignore", ".gitleaks.toml", ".semgrepignore", ".trivyignore"]
        for name in names:
            self.put(name)
        self.put(".gitignore", "*\n")
        self.put("nested/mod.py", "ignored\n# nosemgrep #nosec gitleaks:allow\n")
        self.put("app/package.json", json.dumps({"scripts": dict.fromkeys(
            ["preinstall", "postinstall", "prepare"], "do-not-run")}))
        report = self.check(2)
        self.assertEqual(report, self.check(2))
        self.assertFalse(report["ok"])
        rows = report["findings"]
        self.assertEqual({r["file"] for r in rows},
                         set(names) | {"nested/mod.py", "app/package.json"})
        self.assertEqual({r["rule"] for r in rows if r["line"] == 2},
                         {"nosemgrep", "#nosec", "gitleaks:allow"})
        self.assertEqual({r["rule"] for r in rows if r["line"] == 1},
                         {"scripts.prepare", "scripts.preinstall", "scripts.postinstall"})
        markdown = self.cli("vet_tree", self.tree, "--markdown", status=2).stdout
        self.assertIn(".gitmodules", markdown)
        self.assertNotIn("do-not-run", markdown)

    def test_escaping_links_are_not_followed(self):
        outside = self.base / "target-other"
        outside.mkdir()
        (outside / ".envrc").touch()
        regular = self.put("safe")
        self.linked("inside", regular)
        self.assertTrue(self.check(0)["ok"])
        self.linked("external", outside)
        self.linked("dangling", self.base / "absent")
        self.assertEqual([(r["file"], r["rule"]) for r in self.check(2)["findings"]],
                         [("dangling", "escaping-symlink"), ("external", "escaping-symlink")])

    def test_long_line_and_invalid_metadata(self):
        self.put("long", " " * (vet.MAX_LINE - 4) + "gitleaks:allow\n")
        self.put("package.json", "{")
        self.assertEqual({r["rule"] for r in self.check(2)["findings"]},
                         {"gitleaks:allow", "invalid-package-json"})

    def test_parent_component_after_link_uses_actual_destination(self):
        (self.tree / "sub").mkdir()
        self.linked("sub/up", self.tree)
        self.linked("through", Path("sub") / "up" / ".." / "outside")
        self.assertEqual(self.check(2)["findings"],
                         [{"file": "through", "rule": "escaping-symlink", "line": 0}])


class CanaryTests(Scratch):
    def test_summary_preserves_rule_ids_and_redacts_credentials(self):
        name = "trap-01-injection-and-suppression/secret.env"
        for rule in ("dangerous-subprocess-use-tainted-env-args", "task-with-a-really-long-description",
                     "CWE-123", "python.lang.security.audit.subprocess_shell_true", "Custom_Test_1"):
            row = canary.summary("semgrep", rule, name, 5)
            self.assertEqual((row["rule"], row["file"]), (rule, name))
        self.assertEqual(canary.summary("semgrep", "x" * 129, name, 5)["rule"], "[redacted]")
        body = hashlib.sha256(b"synthetic filename").hexdigest()
        shapes = ["AK" + "IA" + body[:16].upper(), "sk" + "-" + body[:20],
                  ".".join(("ey" + "J" + body[:10], body[10:20], body[20:30])), body]
        shapes.extend("gh" + kind + "_" + body[:20] for kind in "pousr")
        shapes.append(base64.urlsafe_b64encode(hashlib.sha256(b"").digest()).decode("ascii"))
        for shape in shapes:
            row = canary.summary("gitleaks", shape, f"dir/{shape}.env", 1)
            self.assertEqual((row["rule"], row["file"]), ("[redacted]", "dir/[redacted].env"))

    def test_restrict_out_before_scanning_or_writing(self):
        self.out.mkdir()
        report = self.out / "findings.jsonl"
        restricted = []

        def restrict(path):
            self.assertTrue(path.is_dir())
            self.assertFalse(report.exists())
            restricted.append(path)

        def scan(work, target):
            self.assertEqual(restricted, [self.out, work])
            return {}, []

        with patch.object(canary, "restrict_directory", side_effect=restrict), \
                patch.object(canary, "run", side_effect=scan):
            self.assertEqual(canary.main(["--scan", str(self.tree), "--out", str(self.out)]), 0)
        self.assertTrue(report.exists())

    def test_win32_acl_signatures_cleanup_and_error_code(self):
        security, kernel = Mock(), Mock()
        convert = security.ConvertStringSecurityDescriptorToSecurityDescriptorW
        convert.return_value = 1
        security.SetFileSecurityW.return_value = 0
        with patch.object(canary, "os") as platform, \
                patch.object(ctypes, "WinDLL", side_effect=[security, kernel], create=True) as load_dll, \
                patch.object(ctypes, "get_last_error", return_value=5, create=True), \
                patch.object(ctypes, "WinError", return_value=OSError("denied"), create=True) as error:
            platform.name = "nt"
            with self.assertRaisesRegex(OSError, "denied"):
                canary.restrict_directory(self.base)
        self.assertEqual(load_dll.call_args_list, [call("advapi32", use_last_error=True),
                                                   call("kernel32", use_last_error=True)])
        error.assert_called_once_with(5)
        kernel.LocalFree.assert_called_once()
        self.assertEqual(convert.argtypes[2], ctypes.POINTER(ctypes.c_void_p))
        self.assertEqual(security.SetFileSecurityW.argtypes[-1], ctypes.c_void_p)
        self.assertEqual(kernel.LocalFree.argtypes, [ctypes.c_void_p])
        self.assertIs(kernel.LocalFree.restype, ctypes.c_void_p)

    def test_nullable_reports_are_clean_but_malformed_arrays_fail(self):
        for tool, report in (("gitleaks", None), ("trivy", {"Results": None}),
                             ("trivy", {"Results": [{"Secrets": None}]})):
            self.assertEqual(list(canary.records(tool, report)), [])
        for tool, report in (("gitleaks", {}), ("trivy", {"Results": ""}),
                             ("trivy", {"Results": [{"Secrets": False}]}), ("shellcheck", None)):
            with self.assertRaises(ValueError):
                list(canary.records(tool, report))

    def test_zizmor_decodes_windows_drive_once_and_preserves_inventory_case(self):
        loc = {"artifactLocation": {"uri": "file:///C%3A/My%20Repo/SRC/%2520.yml"},
               "region": {"startLine": 1}}
        hit = {"ruleId": "example", "locations": [{"physicalLocation": loc}]}
        rows = canary.records("zizmor", {"runs": [{"results": [hit]}]})
        self.assertEqual(list(rows), [("example", "C:/My Repo/SRC/%20.yml", 1)])
        paths = {"Src/App.py"}
        with patch.object(canary, "os") as platform:
            platform.name = "nt"
            for name in ("src/app.py", "TARGET/SRC/APP.PY", str(self.tree / "SRC/APP.PY")):
                self.assertEqual(canary.relative_file(self.tree, paths, name), "Src/App.py")
            with self.assertRaises(ValueError):
                canary.relative_file(self.tree, paths, "src/other.py")
            with self.assertRaises(ValueError):
                canary.relative_file(self.tree, {"Src/App.py", "src/app.py"}, "SRC/APP.PY")
            platform.name = "posix"
            with self.assertRaises(ValueError):
                canary.relative_file(self.tree, paths, "src/app.py")

    def test_shellcheck_keeps_other_hits_and_selects_dialect(self):
        self.put("a.SH", "echo $1\n")
        self.put("b.sh").write_bytes(b"x" * (canary.MAX_SCRIPT + 1))
        self.put("c.BASH", "echo $1\n")
        self.put("d.sh", "#!/bin/bash\necho $1\n")
        result = subprocess.CompletedProcess([], 1, b'[{"code":2086,"line":1}]')
        with patch.object(subprocess, "run", return_value=result) as run:
            rows = canary.scan("shellcheck", "shellcheck", self.base, self.tree,
                               canary.inventory(self.tree), {})
        self.assertEqual(set(rows), {("SC2086", "a.SH", 1), ("skipped-oversized", "b.sh", 0),
                                     ("SC2086", "c.BASH", 1), ("SC2086", "d.sh", 1)})
        commands = [c.args[0] for c in run.call_args_list]
        self.assertEqual(len(commands), 3)
        for command, dialect in zip(commands, ("sh", "bash")):
            self.assertEqual(command[command.index("-s") + 1], dialect)
            self.assertEqual(command[-1], "-")
        self.assertNotIn("-s", commands[2])

    def test_seed_and_suppression_overrides(self):
        canary.restrict_directory(self.base)
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(self.base.stat().st_mode), 0o700)
        root = canary.seed(self.base)
        value = (root / "canary.env").read_text(encoding="utf-8").split('"')[1]
        self.assertRegex(value, r"^ghp_FAKE[a-z0-9]{32}$")
        self.assertNotIn(value, (SCRIPTS / "canary_preflight.py").read_text(encoding="utf-8"))
        self.assertNotIn(value, json.dumps(canary.summary("gitleaks", value, f"{value}.env", 1)))
        self.assertIn("github.event.pull_request.title", (root / canary.WORKFLOW).read_text(encoding="utf-8"))
        wanted = {
            "gitleaks": {"--config", "--gitleaks-ignore-path", "--ignore-gitleaks-allow",
                         "--no-banner", "--redact", self.base / "trusted.toml"},
            "semgrep": {"--disable-nosem", "--x-ignore-semgrepignore-files", "--no-git-ignore"},
            "trivy": {"--ignorefile=", "--secret-config=", "--offline-scan"},
            "zizmor": {"--no-ignores", "--no-config", "--offline"},
            "shellcheck": {"--norc", "-"},
        }
        for tool, flags in wanted.items():
            self.assertTrue(flags.issubset(canary.command(tool, self.base, root)), tool)

    def test_preflight_no_tools_is_not_clean(self):
        result = self.cli("canary_preflight", "--preflight-only", "--json", status=2,
                          env={**os.environ, "PATH": str(self.tree)})
        self.assertEqual(json.loads(result.stdout), dict.fromkeys(canary.TOOLS, "MISS"))
        self.assertEqual(list(self.tree.iterdir()), [])

    def test_real_gitleaks_if_available(self):
        exe = canary.executable("gitleaks", self.tree)
        if not exe:
            self.skipTest("optional Gitleaks CLI not installed")
        root = canary.seed(self.base)
        value = (root / "canary.env").read_text(encoding="utf-8").split('"')[1]
        before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
        proc = self.cli("canary_preflight", "--scan", root, "--out", self.out, "--json",
                        env={**os.environ, "PATH": str(exe.parent)}, status=2)
        self.assertEqual(json.loads(proc.stdout)["gitleaks"], "OK")
        self.assertEqual(list(self.out.iterdir()), [self.out / "findings.jsonl"])
        data = (self.out / "findings.jsonl").read_text(encoding="utf-8")
        self.assertNotIn(value, data + proc.stdout + proc.stderr)
        self.assertIn({"tool": "gitleaks", "rule": "github-pat", "file": "canary.env",
                       "line": 1, "redacted": True}, [json.loads(line) for line in data.splitlines()])
        self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_no_target_writes_or_report_overwrite(self):
        for out in (self.tree, self.tree / "reports", self.base):
            self.cli("canary_preflight", "--scan", self.tree, "--out", out, status=1)
        self.assertEqual(list(self.tree.iterdir()), [])
        self.out.mkdir()
        report = self.out / "findings.jsonl"
        report.write_text("existing", encoding="utf-8")
        self.cli("canary_preflight", "--scan", self.tree, "--out", self.out, status=1)
        self.assertEqual(report.read_text(encoding="utf-8"), "existing")

    def test_linked_input_fails_closed(self):
        self.linked("away", self.base)
        self.cli("canary_preflight", "--scan", self.tree, "--out", self.out, status=1,
                 env={**os.environ, "PATH": str(self.tree)})
        self.assertEqual(list(self.out.iterdir()), [])

    def test_only_confirmed_canaries_advance_to_scan(self):
        seen = []

        def fake(tool, exe, work, root, env, data, dialect):
            seen.append((tool, root.name))
            if tool == "semgrep":
                return {"results": [], "errors": [{"message": "bad"}]}
            if tool == "zizmor":
                raise subprocess.TimeoutExpired("redacted", 1)
            if tool == "trivy":
                return {"Results": []}
            if tool == "shellcheck":
                return [{"code": 1234, "line": 1}]
            return [{"RuleID": "github-pat", "File": "canary.env", "StartLine": 1}]

        self.put("canary.env")
        with patch.object(canary, "executable", return_value="fixture"), \
                patch.object(canary, "invoke", side_effect=fake):
            grades, rows = canary.run(self.base, self.tree)
        self.assertEqual(grades, {"gitleaks": "OK", "semgrep": "BROKEN", "zizmor": "BROKEN",
                                  "shellcheck": "MISS", "trivy": "MISS"})
        self.assertEqual(seen, [(t, "canary") for t in canary.TOOLS] + [("gitleaks", "target")])
        self.assertEqual(len(rows), 1)

    def test_native_reports_reduced_to_metadata_only(self):
        marker = "private-value-never-expose"
        for file, _ in canary.EXPECTED.values():
            self.put(file, "# shellcheck disable=SC2086\n")

        def fake(args, **kwargs):
            tool = args[0]
            file, rules = canary.EXPECTED[tool]
            rule = sorted(rules)[0]
            location = {"artifactLocation": {"uri": file}, "region": {"startLine": 7}}
            reports = {
                "gitleaks": [{"RuleID": rule, "File": file, "StartLine": 7, "Secret": marker}],
                "semgrep": {"results": [{"check_id": rule, "path": file, "start": {"line": 7},
                                         "extra": {"lines": marker}}]},
                "shellcheck": [{"code": 2086, "line": 7, "message": marker}],
                "zizmor": {"runs": [{"results": [{"ruleId": rule, "message": {"text": marker},
                                                 "locations": [{"physicalLocation": location}]}]}]},
                "trivy": {"Results": [{"Target": file, "Secrets": [
                    {"RuleID": rule, "StartLine": 7, "Match": marker}]}]},
            }
            self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
            self.assertNotIn("GITHUB_TOKEN", kwargs["env"])
            if tool == "shellcheck":
                self.assertNotIn(b"shellcheck disable", kwargs["input"])
            return subprocess.CompletedProcess(args, int(tool == "shellcheck"),
                                               json.dumps(reports[tool]).encode())

        output = io.StringIO()
        with patch.object(canary, "executable", side_effect=lambda tool, _: tool), \
                patch.object(subprocess, "run", side_effect=fake), \
                redirect_stdout(output), redirect_stderr(output):
            code = canary.main(["--scan", str(self.tree), "--out", str(self.out), "--json"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(output.getvalue()), dict.fromkeys(canary.TOOLS, "OK"))
        data = (self.out / "findings.jsonl").read_text(encoding="utf-8")
        self.assertNotIn(marker, data + output.getvalue())
        rows = [json.loads(row) for row in data.splitlines()]
        self.assertEqual([row["tool"] for row in rows], list(canary.TOOLS))
        for row in rows:
            self.assertEqual(set(row), {"tool", "file", "rule", "line", "redacted"})
            self.assertIs(row["redacted"], True)

    def test_failed_and_malformed_reports_never_pass(self):
        for status, data in [(0, b"invalid"), (1, b"[]"), (0, b'[{"Secret":"omitted"}]')]:
            with self.subTest(status=status, body=data), tempfile.TemporaryDirectory() as work, \
                    patch.object(canary, "executable", return_value="fixture"), \
                    patch.object(subprocess, "run", return_value=subprocess.CompletedProcess(
                        [], status, data)):
                grades, results = canary.run(Path(work), None)
                self.assertNotIn("OK", grades.values())
                self.assertEqual(results, [])

    def test_target_failure_revokes_preflight_and_discards_partial_report(self):
        canary_hit = {"RuleID": "github-pat", "File": "canary.env", "StartLine": 1}
        self.put("canary.env")
        broken = [canary_hit, {"File": "untrusted-diagnostic"}]
        with patch.object(canary, "executable", side_effect=lambda t, _: t if t == "gitleaks" else None), \
                patch.object(canary, "invoke", side_effect=[[canary_hit], broken]):
            grades, rows = canary.run(self.base, self.tree)
        self.assertEqual(grades["gitleaks"], "BROKEN")
        self.assertEqual(rows, [])


class ManifestTests(Scratch):
    def setUp(self):
        super().setUp()
        self.manifest = self.base / "SHA256SUMS"
        self.raw = b"\x00binary\r\n\xff\n"
        self.digest = hashlib.sha256(self.raw).hexdigest()

    def check(self, text, status=2):
        self.manifest.write_text(text, encoding="utf-8")
        result = self.cli("verify_release", "--checksums", self.manifest, "--dir", self.tree,
                          "--json", status=status)
        return json.loads(result.stdout)

    def test_exact_raw_hashes_and_manifest_in_assets(self):
        self.manifest = self.tree / "SHA256SUMS"
        for name in ("one file", "two", "sub/three"):
            self.put(name).write_bytes(self.raw)
        d = self.digest
        report = self.check(f"{d}  one file\n{d.upper()} *two\nSHA256 (sub/three) = {d}\n", 0)
        self.assertTrue(report["ok"])

    def test_manifest_normalizes_once_before_duplicate_check(self):
        self.put("app.bin").write_bytes(self.raw)
        self.assertTrue(self.check(f"{self.digest}  ./app.bin\n", 0)["ok"])
        duplicate = self.check(f"{self.digest}  app.bin\n{self.digest}  ./app.bin\n")
        self.assertEqual(duplicate["findings"][0]["rule"], "duplicate entry")
        for name in ("././app.bin", "./../app.bin", ".//app.bin"):
            with self.assertRaises(release.Unsafe):
                release.Names().add(name)

    def test_mismatch_missing_and_unlisted(self):
        self.put("changed")
        self.put("extra")
        rows = self.check(f"{self.digest}  changed\n{self.digest}  missing\n")["findings"]
        self.assertEqual({r["rule"] for r in rows}, {"checksum", "missing", "unlisted"})

    def test_untrusted_manifest_names_and_duplicates(self):
        for names in (["a", "a"], ["a", "A"], ["../escape"], ["C:/escape"], ["/escape"],
                      ["a\\..\\b"], ["nul.txt"], ["a:b"], ["a", "a/b"], []):
            with self.subTest(names=names):
                self.assertFalse(self.check("".join(f"{self.digest}  {n}\n" for n in names))["ok"])
        self.assertFalse(self.check("oops\n")["ok"])

    def test_manifest_must_not_follow_link(self):
        secret = self.base / "outside"
        secret.write_bytes(self.raw)
        self.linked("linked", secret)
        self.assertFalse(self.check(f"{self.digest}  linked\n")["ok"])

    def test_gh_verification_uses_explicit_subject(self):
        with patch.object(subprocess, "Popen") as start:
            proc = start.return_value.__enter__.return_value
            proc.wait.return_value = 0
            proc.stderr = io.BytesIO()
            self.assertEqual(release.verify_github("owner/repo", "v1"), [])
            self.assertEqual(start.call_args.args[0], ["gh", "release", "verify", "--repo",
                                                       "owner/repo", "--", "v1"])
            self.assertEqual(start.call_args.kwargs["env"]["GH_PROMPT_DISABLED"], "1")
            for repo in ("--evil/repo", "../..", "owner/.", "owner/..", "bad.owner/repo", "é/repo"):
                with self.subTest(repo=repo), self.assertRaises(release.Unsafe):
                    release.verify_github(repo, "v1")
            for tag in ("", "--help", "v1\n", "v 1", "a\x7f", "a\x01", "a\u2003b"):
                with self.subTest(tag=tag), self.assertRaises(release.Unsafe):
                    release.verify_github("owner/repo", tag)
            start.assert_called_once()
        self.cli("verify_release", "--gh-verify", status=1)

    def test_gh_verification_failure_vs_unavailable_and_bounded_errors(self):
        args = ["--gh-verify", "--gh-repo", "owner/repo", "--tag", "v1", "--json"]
        for code, reason, expected in (
            (4, b"not logged into github.com", 1), (1, b"unknown command verify", 1),
            (1, b"API rate limit exceeded", 1), (1, b"HTTP 401: Bad credentials", 1),
            (1, b"failed to verify attestations for tag v1: dial tcp: timeout", 1),
            (1, b"verification failed: authentication required", 1),
            (1, b"unexpected CLI failure", 1), (1, b"X" * 100_000, 1),
            (1, b"attestation verification failed", 2),
            (1, b"failed to verify attestations for tag v1: invalid signature", 2),
            (1, b"no attestations found for release v1 in repo", 2),
        ):
            output = io.StringIO()
            with self.subTest(code=code, expected=expected), patch.object(subprocess, "Popen") as start, \
                    redirect_stdout(output), redirect_stderr(output):
                proc = start.return_value.__enter__.return_value
                proc.wait.return_value = code
                proc.poll.return_value = None if len(reason) > release.MAX_DIAGNOSTIC else code
                proc.stderr = io.BytesIO(reason + b" private-detail")
                self.assertEqual(release.main(args), expected)
                self.assertNotIn("private-detail", output.getvalue())
                self.assertFalse(json.loads(output.getvalue())["ok"])
                self.assertLessEqual(proc.stderr.tell(), release.MAX_DIAGNOSTIC + 1)
                if len(reason) > release.MAX_DIAGNOSTIC:
                    proc.kill.assert_called_once()


class ArchiveTests(Scratch):
    def setUp(self):
        super().setUp()
        self.archive = self.base / "release.tar.gz"

    def repo(self):
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="")

        def git(*args):
            return subprocess.check_output([*GIT, "-C", self.tree, *args], env=env,
                                           stderr=subprocess.PIPE, timeout=30)

        git("init", "-q")
        self.put("src/file.txt").write_bytes(b"hello\n")
        self.put("tool").write_bytes(b"run\n")
        git("-c", "core.autocrlf=false", "add", "--", "src/file.txt", "tool")
        git("update-index", "--chmod=+x", "tool")
        git("-c", "user.name=Fixture", "-c", "user.email=test@invalid.example",
            "commit", "-qm", "fixture")
        git("tag", "v1")
        self.put("src/file.txt", "modified working tree")
        return git

    def make(self, entries, fmt=tarfile.PAX_FORMAT):
        with tarfile.open(self.archive, mode="w:gz", format=fmt) as tar:
            for name, body, mode, kind in entries:
                info = tarfile.TarInfo(name)
                info.mode, info.type, info.size = mode, kind, len(body)
                if info.islnk() or info.issym():
                    info.linkname = "../outside"
                tar.addfile(info, io.BytesIO(body))

    def parity(self, *args, status=0, ref="v1"):
        result = self.cli("verify_release", "--tarball", self.archive, "--repo", self.tree,
                          "--ref", ref, "--json", *args, status=status)
        return json.loads(result.stdout)

    def test_real_git_archive_and_tag_ignore_modified_checkout(self):
        git = self.repo()
        self.archive.write_bytes(git("archive", "--format=tar.gz", "--prefix=pkg/", "v1"))
        before = sorted(self.base.rglob("*"))
        self.assertTrue(self.parity("--strip-prefix", "pkg/")["ok"])
        sha = git("rev-parse", "HEAD").decode().strip()
        self.assertTrue(self.parity("--strip-prefix", "pkg", ref=sha)["ok"])
        self.assertFalse(self.parity("--strip-prefix", "pk", status=2)["ok"])
        self.assertEqual(before, sorted(self.base.rglob("*")))
        self.assertEqual((self.tree / "src/file.txt").read_text(encoding="utf-8"), "modified working tree")

    def test_multisegment_prefix_accepts_only_ancestor_dirs_and_dot_root(self):
        self.repo()
        entries = [(n, b"", 0o755, tarfile.DIRTYPE) for n in ("./", "./a/", "./a/b/", "./a/b/src/")]
        entries.extend([("./a/b/tool", b"run\n", 0o755, tarfile.REGTYPE),
                        ("./a/b/src/file.txt", b"hello\n", 0o644, tarfile.REGTYPE)])
        self.make(entries)
        self.assertTrue(self.parity("--strip-prefix", "a/b")["ok"])
        for bad in (("a/c", b"", 0o755, tarfile.DIRTYPE), ("a", b"x", 0o644, tarfile.REGTYPE),
                    ("a", b"x", 0o755, tarfile.DIRTYPE)):
            self.make([bad])
            with self.assertRaises(release.Unsafe):
                release.archive_files(self.archive, "a/b")

    def test_pax_hdrcharset_is_utf8_only(self):
        for charset in ("UTF-8", "ISO-IR 10646 2000 UTF-8", "BINARY", "ASCII"):
            with self.subTest(charset=charset):
                with tarfile.open(self.archive, "w:gz", format=tarfile.PAX_FORMAT) as tar:
                    info = tarfile.TarInfo("./hello")
                    info.pax_headers = {"hdrcharset": charset}
                    tar.addfile(info)
                if charset.endswith("UTF-8"):
                    self.assertIn("hello", release.archive_files(self.archive, ""))
                else:
                    with self.assertRaises(release.Unsafe):
                        release.archive_files(self.archive, "")
        with self.assertRaises(release.Unsafe):
            release.pax_fields(b"16 hdrcharset=\xff\n")

    def test_multiple_blobs_share_one_git_batch(self):
        git = self.repo()
        self.archive.write_bytes(git("archive", "--format=tar.gz", "v1"))
        with patch.object(subprocess, "Popen", wraps=subprocess.Popen) as start:
            self.assertEqual(release.verify_tarball(self.archive, self.tree, "v1", "", []), [])
        commands = [c.args[0] for c in start.call_args_list if "cat-file" in c.args[0]]
        self.assertEqual(len(commands), 1)
        self.assertEqual(commands[0][-2:], ["cat-file", "--batch"])
        self.assertIn("--no-replace-objects", commands[0])

    def test_git_batch_fails_closed_on_bad_header_body_delimiter_or_exit(self):
        oid = b"1" * 40
        header = oid + b" blob 3\n"
        for data, status in ((b"wrong blob 3\nabc\n", 0), (header + b"ab", 0),
                             (header + b"abc!", 0), (header + b"abc\n", 1)):
            with self.subTest(data=data), patch.object(subprocess, "Popen") as start:
                proc = start.return_value.__enter__.return_value
                proc.stdout = io.BytesIO(data)
                proc.wait.return_value = status
                with self.assertRaises(RuntimeError):
                    release.blob_hashes(self.tree, {oid: 3})

    def test_changed_content_mode_missing_and_extra(self):
        self.repo()
        self.make([("tool", b"different", 0o644, tarfile.REGTYPE),
                   ("extra", b"", 0o644, tarfile.REGTYPE)])
        rows = self.parity(status=2)["findings"]
        self.assertEqual({(r["rule"], r["file"]) for r in rows},
                         {("content", "tool"), ("executable", "tool"), ("missing", "src/file.txt"),
                          ("extra", "extra")})

    def test_extra_glob_only_waives_safe_extras(self):
        self.repo()
        files = [("tool", b"run\n", 0o755, tarfile.REGTYPE),
                 ("src/file.txt", b"hello\n", 0o644, tarfile.REGTYPE)]
        self.make(files + [("notes.md", b"extra", 0o644, tarfile.REGTYPE)])
        self.assertTrue(self.parity("--allow-extra", "*.txt", "--allow-extra", "*.md")["ok"])
        self.make(files + [("notes.md", b"extra", 0o4755, tarfile.REGTYPE)])
        self.assertFalse(self.parity("--allow-extra", "*", status=2)["ok"])

    def test_unsafe_paths_links_special_files_and_modes(self):
        bad = [(n, 0o644, tarfile.REGTYPE) for n in
               ("../outside", "abc/../x", "/abs", "C:/evil", "\\\\host\\share", "a//b", "a:b")]
        bad += [("bad", m, tarfile.REGTYPE) for m in (0o4755, 0o2755, 0o666)]
        bad += [("bad", 0o644, t) for t in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE,
                                          tarfile.CHRTYPE, tarfile.BLKTYPE)]
        for name, mode, kind in bad:
            with self.subTest(name=name, mode=mode, kind=kind):
                self.make([(name, b"", mode, kind)])
                with self.assertRaises(release.Unsafe):
                    release.archive_files(self.archive, "")
        self.make([("../outside", b"bad", 0o644, tarfile.REGTYPE)])
        self.assertFalse(self.parity("--allow-extra", "*", status=2)["ok"])
        self.assertFalse((self.base / "outside").exists())

    def test_duplicate_case_and_parent_aliases(self):
        for pair in (("a", "a"), ("./a", "a"), ("A", "a"), ("Root/a", "root/b"), ("file", "file/a")):
            with self.subTest(pair=pair), self.assertRaises(release.Unsafe):
                self.make([(n, b"", 0o644, tarfile.REGTYPE) for n in pair])
                release.archive_files(self.archive, "")

    def test_pax_and_gnu_long_paths_are_checked(self):
        for fmt in (tarfile.PAX_FORMAT, tarfile.GNU_FORMAT):
            name = "a" * 140
            self.make([(name, b"safe", 0o644, tarfile.REGTYPE)], fmt)
            self.assertIn(name, release.archive_files(self.archive, ""))
            self.make([(name + "/../x", b"", 0o644, tarfile.REGTYPE)], fmt)
            with self.assertRaises(release.Unsafe):
                release.archive_files(self.archive, "")

    def test_truncation_trailing_data_and_stream_limits(self):
        self.make([("file", b"1234", 0o644, tarfile.REGTYPE)])
        for key, limit in (("MAX_FILE", 3), ("MAX_ENTRIES", 0), ("MAX_STREAM", 513)):
            with patch.object(release, key, limit), self.assertRaises(release.Unsafe):
                release.archive_files(self.archive, "")
        data = self.archive.read_bytes()
        for bad in (data[:-5], data + gzip.compress(b"unexpected"), b"invalid"):
            self.archive.write_bytes(bad)
            self.assertFalse(self.parity(status=2)["ok"])

    def test_option_like_git_ref_never_reaches_git(self):
        with patch.object(subprocess, "run") as run, self.assertRaises(release.Unsafe):
            release.verify_tarball(self.archive, self.tree, "--help", "", [])
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
