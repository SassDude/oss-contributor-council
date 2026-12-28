"""Run the native installer against disposable targets, never the user's skills."""

import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.target = Path(temp.name).resolve() / "new skills"

    def install(self, *, dry=False, force=False, target=None, success=True):
        path = str(target or self.target)
        if os.name == "nt":
            args = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
                    "Bypass", "-File", str(ROOT / "install.ps1"), "-Target", path]
            if dry:
                args.append("-DryRun")
            if force:
                args.append("-Force")
        else:
            args = [str(ROOT / "install.sh"), "--target", path]
            if dry:
                args.append("--dry-run")
            if force:
                args.append("--force")
        result = subprocess.run(args, cwd=self.target.parent, timeout=90, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors="replace")
        self.assertEqual(result.returncode == 0, success, result.stdout)
        return result.stdout

    def test_clean_install_and_repeat(self):
        self.install(dry=True)
        self.assertFalse(self.target.exists())
        self.install()
        expected = {p.relative_to(ROOT / "skills"): p for p in (ROOT / "skills").rglob("*.md")}
        expected.update({p.relative_to(ROOT): p for p in (ROOT / "scripts").glob("*.py")})
        self.assertEqual(len(expected), 16)
        self.assertEqual({p.relative_to(self.target) for p in self.target.rglob("*") if p.is_file()},
                         set(expected))
        for rel, src in expected.items():
            self.assertEqual((self.target / rel).read_bytes(), src.read_bytes(), rel)
        self.assertIn(f"0 file(s) installed, {len(expected)} skipped (0 conflict(s))", self.install())

    def test_local_changes_and_unmanaged_files_survive(self):
        skill = self.target / "oss-council"
        skill.mkdir(parents=True)
        local = skill / "SKILL.md"
        extra = skill / "personal.md"
        local.write_bytes(b"local edits")
        extra.write_bytes(b"personal notes")
        self.assertIn("1 conflict(s)", self.install())
        self.assertEqual(local.read_bytes(), b"local edits")
        self.install(force=True)
        self.assertEqual(local.read_bytes(), (ROOT / "skills/oss-council/SKILL.md").read_bytes())
        self.assertEqual(extra.read_bytes(), b"personal notes")

    def test_overlapping_dry_run_is_rejected(self):
        output = self.install(target=ROOT / "skills", dry=True, force=True, success=False)
        self.assertIn("overlap", output.lower())

    def test_all_targets_and_commands_in_disposable_home(self):
        home = str(self.target)
        env = {**os.environ, "HOME": home, "USERPROFILE": home}
        if os.name == "nt":
            # Reproduce Windows PowerShell hosts without the Get-FileHash function.
            env["INSTALLER"] = str(ROOT / "install.ps1")
            args = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
                    "Bypass", "-Command", r"""
                $ErrorActionPreference = 'Stop'
                if ($HOME -ne $env:USERPROFILE) { throw 'Expected a disposable home' }
                Import-Module Microsoft.PowerShell.Management
                Import-Module Microsoft.PowerShell.Utility
                $PSModuleAutoLoadingPreference = 'None'
                if (Test-Path -LiteralPath 'Function:\Get-FileHash') {
                    Remove-Item -LiteralPath 'Function:\Get-FileHash'
                }
                & $env:INSTALLER -Target all -WithCommands
            """]
        else:
            args = [str(ROOT / "install.sh"), "--target", "all", "--with-commands"]
        # This copies all three destinations and can cross the WSL filesystem boundary.
        result = subprocess.run(args, cwd=self.target.parent, env=env, timeout=240,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, errors="replace")
        self.assertEqual(result.returncode, 0, result.stdout)
        for preset in (".claude", ".codex", ".agents"):
            base = self.target / preset / "skills"
            for src in (ROOT / "skills").rglob("*.md"):
                self.assertEqual((base / src.relative_to(ROOT / "skills")).read_bytes(), src.read_bytes())
            for src in (ROOT / "scripts").glob("*.py"):
                self.assertEqual((base / "scripts" / src.name).read_bytes(), src.read_bytes())
        commands = list((ROOT / ".claude/commands").glob("oss-*.md"))
        self.assertEqual(len(commands), 5)
        for src in commands:
            self.assertEqual((self.target / ".claude/commands" / src.name).read_bytes(), src.read_bytes())
