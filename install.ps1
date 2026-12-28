<#
.SYNOPSIS
    Clean, zero-network local installer for OSS Contributor Council skills and helper scripts.

.DESCRIPTION
    Copies required local skills/oss-* directories and scripts/ files from this repository into a
    target agent skill directory, and optionally copies .claude/commands/oss-*.md into
    $HOME\.claude\commands\.

    Safety guarantees:
      - Zero network calls (strictly local filesystem copy from this repository).
      - Never mutates system configs, shell profiles, or harness settings files.
      - Never installs hooks silently.
      - Validates an explicit required manifest (5 skills + references + 6 scripts) before planning.
      - Walks every ancestor component of source and destination paths and refuses symlinks,
        junctions, broken links, or reparse points (including in -DryRun mode).
      - Refuses any target that equals, contains, or is inside the source repository (including
        resolved aliases/subst/8.3 paths, enforced in -DryRun mode as well).
      - Stages and validates copies in a temporary directory, then overwrites ONLY managed files
        on -Force upgrades so unrelated user files in destination folders survive intact.
      - Skips existing destinations unless -Force is explicitly provided, reporting differing
        pre-existing files as conflicts.

.PARAMETER Target
    Destination harness or custom directory path:
      claude        -> $HOME\.claude\skills  (default)
      codex         -> $HOME\.codex\skills
      agents        -> $HOME\.agents\skills
      all           -> installs to claude, codex, and agents
      <custom-path> -> installs to the specified directory path

.PARAMETER WithCommands
    Optionally copy .claude/commands/oss-*.md into $HOME\.claude\commands\.

.PARAMETER DryRun
    Run all security and manifest preflights and print planned operations without modifying files.

.PARAMETER Force
    Overwrite existing managed files inside oss-* skills, scripts/, and (with -WithCommands)
    oss-*.md commands. Unrelated user files in destination directories are never deleted.

.PARAMETER Help
    Display usage information and exit.

.EXAMPLE
    .\install.ps1 -DryRun

.EXAMPLE
    .\install.ps1 -Target all -WithCommands -DryRun

.EXAMPLE
    .\install.ps1 -Target codex -Force

.EXAMPLE
    .\install.ps1 -Target "C:\Users\alice\custom-skills" -DryRun
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [string]$Target = 'claude',

    [switch]$WithCommands,

    [switch]$DryRun,

    [switch]$Force,

    [Alias('h')]
    [switch]$Help
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# Explicit required manifest shared with install.sh
$RequiredSkillFiles = [ordered]@{
    'oss-backlog-triage' = @('SKILL.md', 'references/triage-schemas.md')
    'oss-council'        = @('SKILL.md', 'references/council-protocol.md')
    'oss-security-audit' = @('SKILL.md', 'references/fp-gate-and-router.md')
    'oss-skill-evolver'  = @('SKILL.md', 'references/evolver-loop.md')
    'oss-surgical-pr'    = @('SKILL.md', 'references/pr-gates-and-maintenance.md')
}

$RequiredScripts = @(
    'canary_preflight.py',
    'dedup_comments.py',
    'eval_runner.py',
    'snapshot_github.py',
    'verify_release.py',
    'vet_tree.py'
)

$RequiredCommands = @(
    'oss-council.md',
    'oss-disprove.md',
    'oss-security.md',
    'oss-surgical-pr.md',
    'oss-triage.md'
)

function Show-Usage {
    Write-Output @"
OSS Contributor Council - Local Skill Installer (PowerShell 5.1+)

Usage:
  .\install.ps1 [-Target <claude|codex|agents|all|custom-path>] [-WithCommands] [-DryRun] [-Force] [-Help]

Options:
  -Target        Target skill directory preset or custom path (default: claude)
                   claude  -> <HOME>\.claude\skills
                   codex   -> <HOME>\.codex\skills
                   agents  -> <HOME>\.agents\skills
                   all     -> installs into claude, codex, and agents
                   <path>  -> installs into <path>
  -WithCommands  Also copy .claude\commands\oss-*.md into <HOME>\.claude\commands
  -DryRun        Run all preflights and print planned operations without writing any files
  -Force         Overwrite existing managed skill, script, and command files (preserves user files)
  -Help, -h      Show this help message

Safety Guarantees:
  - Zero network calls; validates an explicit manifest of 5 skills + references + 6 scripts.
  - Never mutates system configs, profiles, or harness settings, and never installs hooks.
  - Rejects symlinks/junctions/reparse points across all ancestor components (source and target).
  - Rejects self-install or overlapping source/destination trees (even in -DryRun).
  - Stages and hash-verifies files before copying; never deletes unrelated user files.
"@
}

if ($Help) {
    Show-Usage
    exit 0
}

if ([string]::IsNullOrWhiteSpace($Target)) {
    Write-Error 'Parameter -Target cannot be empty. Use claude, codex, agents, all, or a custom directory path.'
    exit 2
}

$UserHome = $HOME
if ([string]::IsNullOrWhiteSpace($UserHome)) {
    $UserHome = $env:USERPROFILE
}
if ([string]::IsNullOrWhiteSpace($UserHome)) {
    Write-Error 'Could not determine user home directory ($HOME or $env:USERPROFILE).'
    exit 1
}

if ([System.Environment]::OSVersion.Platform -eq [System.PlatformID]::Win32NT) {
    if (-not ([System.Management.Automation.PSTypeName]'OssCouncilPathUtil').Type) {
        Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Text;

public static class OssCouncilPathUtil {
    private const uint FILE_READ_ATTRIBUTES = 0x0080;
    private const uint FILE_SHARE_READ = 0x00000001;
    private const uint FILE_SHARE_WRITE = 0x00000002;
    private const uint FILE_SHARE_DELETE = 0x00000004;
    private const uint OPEN_EXISTING = 3;
    private const uint FILE_FLAG_BACKUP_SEMANTICS = 0x02000000;
    private const uint FILE_NAME_NORMALIZED = 0x0;

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern IntPtr CreateFileW(
        string lpFileName, uint dwDesiredAccess, uint dwShareMode,
        IntPtr lpSecurityAttributes, uint dwCreationDisposition,
        uint dwFlagsAndAttributes, IntPtr hTemplateFile);

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern uint GetFinalPathNameByHandleW(
        IntPtr hFile, StringBuilder lpszFilePath, uint cchFilePath, uint dwFlags);

    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool CloseHandle(IntPtr hObject);

    public static string GetFinalPath(string path) {
        IntPtr h = CreateFileW(path, FILE_READ_ATTRIBUTES,
            FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
            IntPtr.Zero, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, IntPtr.Zero);
        if (h == IntPtr.Zero || h == new IntPtr(-1)) {
            return null;
        }
        try {
            uint needed = GetFinalPathNameByHandleW(h, null, 0, FILE_NAME_NORMALIZED);
            if (needed == 0) {
                return null;
            }
            StringBuilder sb = new StringBuilder((int)needed + 2);
            uint len = GetFinalPathNameByHandleW(h, sb, (uint)sb.Capacity, FILE_NAME_NORMALIZED);
            if (len == 0) {
                return null;
            }
            string res = sb.ToString(0, (int)len);
            if (res.StartsWith(@"\\?\UNC\", StringComparison.OrdinalIgnoreCase)) {
                res = @"\\" + res.Substring(8);
            } else if (res.StartsWith(@"\\?\", StringComparison.Ordinal)) {
                res = res.Substring(4);
            }
            return res;
        } finally {
            CloseHandle(h);
        }
    }
}
'@
    }
}

function Combine-Paths {
    param([string[]]$Parts)
    return [System.IO.Path]::Combine($Parts)
}

function Get-PathAttributesSafe {
    param([string]$LiteralPath)
    try {
        return [System.IO.File]::GetAttributes($LiteralPath)
    } catch [System.IO.FileNotFoundException] {
        return $null
    } catch [System.IO.DirectoryNotFoundException] {
        return $null
    } catch {
        $inner = $_.Exception.InnerException
        if ($inner -is [System.IO.FileNotFoundException] -or $inner -is [System.IO.DirectoryNotFoundException]) {
            return $null
        }
        throw
    }
}

function Test-ShouldIgnoreName {
    param([string]$Name)
    if ([string]::IsNullOrEmpty($Name)) {
        return $false
    }
    if ($Name.StartsWith('.')) {
        return $true
    }
    if ($Name -eq '__pycache__' -or $Name -eq 'Thumbs.db') {
        return $true
    }
    if ($Name -like '*.pyc' -or $Name -like '*.pyo') {
        return $true
    }
    return $false
}

function Expand-CustomPath {
    param(
        [string]$RawPath,
        [string]$HomeDir
    )
    $trimmed = $RawPath.Trim()
    if ($trimmed -eq '~') {
        return $HomeDir
    }
    if ($trimmed.StartsWith('~/') -or $trimmed.StartsWith('~\')) {
        return Combine-Paths @($HomeDir, $trimmed.Substring(2))
    }
    return $trimmed
}

function Assert-NoReparsePointAncestors {
    param(
        [string]$RawPath,
        [switch]$AllowLeafFile
    )
    if ([string]::IsNullOrWhiteSpace($RawPath)) {
        throw 'Empty path encountered during symlink/reparse-point validation.'
    }

    $normalizedInput = $RawPath.Trim()
    # Anchor relative paths to logical current directory WITHOUT collapsing ".." first,
    # so "link\..\safe" still inspects "link" before stepping up.
    if ($normalizedInput -match '^[A-Za-z]:(?![\\/])') {
        $driveRoot = [System.IO.Path]::GetFullPath($normalizedInput.Substring(0, 2) + '.')
        $anchored = $driveRoot.TrimEnd('\', '/') + '\' + $normalizedInput.Substring(2)
    } elseif (-not [System.IO.Path]::IsPathRooted($normalizedInput)) {
        $cwd = (Get-Location).ProviderPath
        $anchored = $cwd.TrimEnd('\', '/') + '\' + $normalizedInput
    } else {
        $anchored = $normalizedInput
    }

    $root = ''
    $rest = ''
    if ($anchored -match '^(\\\\|//)([^\\/]+)[\\/]([^\\/]+)(.*)$') {
        $root = '\\' + $Matches[2] + '\' + $Matches[3]
        $rest = $Matches[4]
    } elseif ($anchored -match '^([A-Za-z]:)[\\/](.*)$') {
        $root = $Matches[1] + '\'
        $rest = $Matches[2]
    } elseif ($anchored -match '^([A-Za-z]:)$') {
        $root = $Matches[1] + '\'
        $rest = ''
    } elseif ($anchored.StartsWith('/') -or $anchored.StartsWith('\')) {
        $root = [System.IO.Path]::GetPathRoot([System.IO.Path]::GetFullPath($anchored))
        $rest = $anchored.TrimStart('\', '/')
    } else {
        throw "Unsupported path format during reparse-point check: $RawPath"
    }

    $rootAttr = Get-PathAttributesSafe -LiteralPath $root
    if ($null -ne $rootAttr -and (($rootAttr -band [System.IO.FileAttributes]::ReparsePoint) -ne 0)) {
        throw "Refusing to traverse symlink, junction, or reparse-point root: $root (while validating $RawPath)"
    }

    $rawSegments = @($rest -split '[\\/]' | Where-Object { $_ -ne '' })
    $stack = New-Object System.Collections.Generic.List[string]

    for ($idx = 0; $idx -lt $rawSegments.Count; $idx++) {
        $seg = $rawSegments[$idx]
        if ($seg -eq '.') {
            continue
        }
        if ($seg -eq '..') {
            if ($stack.Count -gt 0) {
                $stack.RemoveAt($stack.Count - 1)
            }
            $curParent = if ($stack.Count -eq 0) { $root } else { $root.TrimEnd('\') + '\' + ($stack -join '\') }
            $pAttr = Get-PathAttributesSafe -LiteralPath $curParent
            if ($null -ne $pAttr -and (($pAttr -band [System.IO.FileAttributes]::ReparsePoint) -ne 0)) {
                throw "Refusing to traverse symlink, junction, or reparse point: $curParent (while validating $RawPath)"
            }
            continue
        }

        $stack.Add($seg)
        $current = $root.TrimEnd('\') + '\' + ($stack -join '\')
        $attr = Get-PathAttributesSafe -LiteralPath $current
        if ($null -ne $attr) {
            if (($attr -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
                throw "Refusing to traverse symlink, junction, or reparse point: $current (while validating $RawPath)"
            }
            $isLastSegment = ($idx -eq ($rawSegments.Count - 1))
            $isDir = (($attr -band [System.IO.FileAttributes]::Directory) -ne 0)
            if (-not $isLastSegment -and -not $isDir) {
                throw "Non-directory ancestor encountered in path: $current (while validating $RawPath)"
            }
            if ($isLastSegment -and -not $AllowLeafFile -and -not $isDir) {
                throw "Expected directory path, found existing file: $current"
            }
        }
    }
}

function Resolve-CanonicalPath {
    param([string]$RawPath)
    $full = [System.IO.Path]::GetFullPath($RawPath)
    $trimmed = $full.TrimEnd('\', '/')
    if ($trimmed -match '^[A-Za-z]:$') {
        $trimmed = $trimmed + '\'
    }

    $probe = $trimmed
    $suffix = New-Object System.Collections.Generic.List[string]

    while ($true) {
        $attr = Get-PathAttributesSafe -LiteralPath $probe
        if ($null -ne $attr) {
            break
        }
        $parent = [System.IO.Path]::GetDirectoryName($probe)
        if ([string]::IsNullOrEmpty($parent) -or $parent -eq $probe) {
            break
        }
        $leaf = [System.IO.Path]::GetFileName($probe)
        $suffix.Insert(0, $leaf)
        $probe = $parent
    }

    $resolvedBase = $probe
    if ([System.Environment]::OSVersion.Platform -eq [System.PlatformID]::Win32NT) {
        $attr = Get-PathAttributesSafe -LiteralPath $probe
        if ($null -ne $attr) {
            $finalPath = [OssCouncilPathUtil]::GetFinalPath($probe)
            if (-not [string]::IsNullOrWhiteSpace($finalPath)) {
                $resolvedBase = $finalPath
            }
        }
    }

    if ($suffix.Count -eq 0) {
        return $resolvedBase
    }
    return Combine-Paths (@($resolvedBase) + $suffix.ToArray())
}

function Test-PathsOverlap {
    param(
        [string]$CanonicalA,
        [string]$CanonicalB
    )
    $a = $CanonicalA.Replace('/', '\').TrimEnd('\').ToLowerInvariant()
    $b = $CanonicalB.Replace('/', '\').TrimEnd('\').ToLowerInvariant()
    if ($a -eq $b) {
        return $true
    }
    if ($a.StartsWith($b + '\') -or $b.StartsWith($a + '\')) {
        return $true
    }
    return $false
}

function Assert-NoOverlapWithSource {
    param(
        [string]$DestPath,
        [string]$DestLabel,
        [string[]]$CanonicalSourceRoots
    )
    $canonDest = Resolve-CanonicalPath -RawPath $DestPath
    foreach ($srcRoot in $CanonicalSourceRoots) {
        if (Test-PathsOverlap -CanonicalA $canonDest -CanonicalB $srcRoot) {
            throw "Refusing self-install / overlapping path: destination $DestLabel ('$canonDest') overlaps source path ('$srcRoot')."
        }
    }
}

function Assert-NoSymlinksInTree {
    param([string]$RootPath)
    Assert-NoReparsePointAncestors -RawPath $RootPath
    $rootAttr = Get-PathAttributesSafe -LiteralPath $RootPath
    if ($null -eq $rootAttr) {
        throw "Required source directory does not exist: $RootPath"
    }
    if (($rootAttr -band [System.IO.FileAttributes]::Directory) -eq 0) {
        throw "Expected source directory, found file: $RootPath"
    }

    $stack = New-Object System.Collections.Generic.Stack[string]
    $stack.Push($RootPath)
    while ($stack.Count -gt 0) {
        $dir = $stack.Pop()
        $entries = [System.IO.Directory]::GetFileSystemEntries($dir)
        foreach ($entry in $entries) {
            $attr = [System.IO.File]::GetAttributes($entry)
            if (($attr -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
                throw "Refusing to traverse or copy symlink, junction, or reparse point: $entry"
            }
            if (($attr -band [System.IO.FileAttributes]::Directory) -ne 0) {
                $name = [System.IO.Path]::GetFileName($entry)
                if (-not (Test-ShouldIgnoreName -Name $name)) {
                    $stack.Push($entry)
                }
            }
        }
    }
}

function Get-NonIgnoredFilesInTree {
    param([string]$RootPath)
    $rootFull = [System.IO.Path]::GetFullPath($RootPath).TrimEnd('\', '/')
    $results = New-Object System.Collections.Generic.List[object]

    $stack = New-Object System.Collections.Generic.Stack[string]
    $stack.Push($rootFull)
    while ($stack.Count -gt 0) {
        $dir = $stack.Pop()
        $entries = [System.IO.Directory]::GetFileSystemEntries($dir)
        [Array]::Sort($entries, [System.StringComparer]::Ordinal)
        foreach ($entry in $entries) {
            $attr = [System.IO.File]::GetAttributes($entry)
            if (($attr -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
                throw "Refusing to copy symlink, junction, or reparse point: $entry"
            }
            $name = [System.IO.Path]::GetFileName($entry)
            if (Test-ShouldIgnoreName -Name $name) {
                continue
            }
            if (($attr -band [System.IO.FileAttributes]::Directory) -ne 0) {
                $stack.Push($entry)
            } else {
                $rel = $entry.Substring($rootFull.Length).TrimStart('\', '/')
                $results.Add([PSCustomObject]@{ FullName = $entry; RelativePath = $rel })
            }
        }
    }
    return @($results | Sort-Object -Property RelativePath)
}

function Get-CouncilFileDigest {
    param([string]$LiteralPath)
    # Get-FileHash can be unavailable when a different shell starts PowerShell 5.1.
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $stream = [System.IO.File]::OpenRead($LiteralPath)
        try {
            return [System.BitConverter]::ToString($sha.ComputeHash($stream))
        } finally {
            $stream.Dispose()
        }
    } finally {
        $sha.Dispose()
    }
}

function Test-FilesIdentical {
    param(
        [string]$PathA,
        [string]$PathB
    )
    $hashA = Get-CouncilFileDigest -LiteralPath $PathA
    $hashB = Get-CouncilFileDigest -LiteralPath $PathB
    return ($hashA -eq $hashB)
}

function Resolve-TargetList {
    param(
        [string]$TargetSpec,
        [string]$HomeDir
    )
    $lower = $TargetSpec.Trim().ToLowerInvariant()
    switch ($lower) {
        'claude' {
            return @(
                [PSCustomObject]@{ Label = 'claude'; Path = (Combine-Paths @($HomeDir, '.claude', 'skills')) }
            )
        }
        'codex' {
            return @(
                [PSCustomObject]@{ Label = 'codex'; Path = (Combine-Paths @($HomeDir, '.codex', 'skills')) }
            )
        }
        'agents' {
            return @(
                [PSCustomObject]@{ Label = 'agents'; Path = (Combine-Paths @($HomeDir, '.agents', 'skills')) }
            )
        }
        'all' {
            return @(
                [PSCustomObject]@{ Label = 'claude'; Path = (Combine-Paths @($HomeDir, '.claude', 'skills')) },
                [PSCustomObject]@{ Label = 'codex';  Path = (Combine-Paths @($HomeDir, '.codex', 'skills')) },
                [PSCustomObject]@{ Label = 'agents'; Path = (Combine-Paths @($HomeDir, '.agents', 'skills')) }
            )
        }
        default {
            $expanded = Expand-CustomPath -RawPath $TargetSpec -HomeDir $HomeDir
            return @(
                [PSCustomObject]@{ Label = 'custom'; Path = $expanded }
            )
        }
    }
}

# --- Phase 1: Source Path Validation & Explicit Manifest Preflight ---

$RawScriptRoot = $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($RawScriptRoot)) {
    $RawScriptRoot = (Get-Location).ProviderPath
}
Assert-NoReparsePointAncestors -RawPath $RawScriptRoot
$RepoRoot = [System.IO.Path]::GetFullPath($RawScriptRoot)

$SkillsSrcRoot = Combine-Paths @($RepoRoot, 'skills')
$ScriptsSrcRoot = Combine-Paths @($RepoRoot, 'scripts')
$CommandsSrcRoot = Combine-Paths @($RepoRoot, '.claude', 'commands')

Assert-NoReparsePointAncestors -RawPath $SkillsSrcRoot
Assert-NoReparsePointAncestors -RawPath $ScriptsSrcRoot
if ($WithCommands) {
    Assert-NoReparsePointAncestors -RawPath $CommandsSrcRoot
}

$MissingManifest = New-Object System.Collections.Generic.List[string]

$ManagedSkillMap = [ordered]@{}
foreach ($skillName in $RequiredSkillFiles.Keys) {
    $skillDir = Combine-Paths @($SkillsSrcRoot, $skillName)
    $dirAttr = Get-PathAttributesSafe -LiteralPath $skillDir
    if ($null -eq $dirAttr) {
        $MissingManifest.Add("skills/$skillName/")
        continue
    }
    Assert-NoSymlinksInTree -RootPath $skillDir

    foreach ($reqRel in $RequiredSkillFiles[$skillName]) {
        $reqPath = Combine-Paths (@($skillDir) + ($reqRel -split '/'))
        Assert-NoReparsePointAncestors -RawPath $reqPath -AllowLeafFile
        $fAttr = Get-PathAttributesSafe -LiteralPath $reqPath
        if ($null -eq $fAttr -or (($fAttr -band [System.IO.FileAttributes]::Directory) -ne 0)) {
            $MissingManifest.Add("skills/$skillName/$reqRel")
        }
    }

    $ManagedSkillMap[$skillName] = @(Get-NonIgnoredFilesInTree -RootPath $skillDir)
}

$ManagedScripts = New-Object System.Collections.Generic.List[object]
$scriptsDirAttr = Get-PathAttributesSafe -LiteralPath $ScriptsSrcRoot
if ($null -eq $scriptsDirAttr -or (($scriptsDirAttr -band [System.IO.FileAttributes]::Directory) -eq 0)) {
    $MissingManifest.Add('scripts/')
} else {
    foreach ($scriptName in $RequiredScripts) {
        $sp = Combine-Paths @($ScriptsSrcRoot, $scriptName)
        Assert-NoReparsePointAncestors -RawPath $sp -AllowLeafFile
        $fAttr = Get-PathAttributesSafe -LiteralPath $sp
        if ($null -eq $fAttr -or (($fAttr -band [System.IO.FileAttributes]::Directory) -ne 0)) {
            $MissingManifest.Add("scripts/$scriptName")
        } else {
            $ManagedScripts.Add([PSCustomObject]@{ FullName = $sp; RelativePath = $scriptName })
        }
    }
}

$ManagedCommands = New-Object System.Collections.Generic.List[object]
$commandsDirAttr = Get-PathAttributesSafe -LiteralPath $CommandsSrcRoot
if ($WithCommands) {
    if ($null -eq $commandsDirAttr -or (($commandsDirAttr -band [System.IO.FileAttributes]::Directory) -eq 0)) {
        $MissingManifest.Add('.claude/commands/')
    } else {
        foreach ($cmdName in $RequiredCommands) {
            $cp = Combine-Paths @($CommandsSrcRoot, $cmdName)
            Assert-NoReparsePointAncestors -RawPath $cp -AllowLeafFile
            $fAttr = Get-PathAttributesSafe -LiteralPath $cp
            if ($null -eq $fAttr -or (($fAttr -band [System.IO.FileAttributes]::Directory) -ne 0)) {
                $MissingManifest.Add(".claude/commands/$cmdName")
            } else {
                $ManagedCommands.Add([PSCustomObject]@{ FullName = $cp; Name = $cmdName })
            }
        }
    }
} elseif ($null -ne $commandsDirAttr -and (($commandsDirAttr -band [System.IO.FileAttributes]::Directory) -ne 0)) {
    foreach ($cmdName in $RequiredCommands) {
        $cp = Combine-Paths @($CommandsSrcRoot, $cmdName)
        $fAttr = Get-PathAttributesSafe -LiteralPath $cp
        if ($null -ne $fAttr -and (($fAttr -band [System.IO.FileAttributes]::ReparsePoint) -eq 0) -and (($fAttr -band [System.IO.FileAttributes]::Directory) -eq 0)) {
            $ManagedCommands.Add([PSCustomObject]@{ FullName = $cp; Name = $cmdName })
        }
    }
}

if ($MissingManifest.Count -gt 0) {
    throw ("Incomplete source pack; missing required manifest item(s): " + ($MissingManifest -join ', '))
}

# --- Phase 2: Target Validation, Ancestor Walk & Self-Install / Overlap Preflight ---

$CanonicalSourceRoots = @(
    (Resolve-CanonicalPath -RawPath $RepoRoot),
    (Resolve-CanonicalPath -RawPath $SkillsSrcRoot),
    (Resolve-CanonicalPath -RawPath $ScriptsSrcRoot),
    (Resolve-CanonicalPath -RawPath $CommandsSrcRoot)
)

$Targets = @(Resolve-TargetList -TargetSpec $Target -HomeDir $UserHome)
$CommandsDestDir = Combine-Paths @($UserHome, '.claude', 'commands')

# Validate ALL destinations and plan every managed file operation BEFORE creating or writing anything.
# These checks run identically in -DryRun and normal mode.
$PlannedOps = New-Object System.Collections.Generic.List[object]
$TargetScriptsPaths = New-Object System.Collections.Generic.List[object]
$SkippedCount = 0
$ConflictCount = 0

foreach ($t in $Targets) {
    Assert-NoReparsePointAncestors -RawPath $t.Path
    $destBase = [System.IO.Path]::GetFullPath($t.Path)
    Assert-NoOverlapWithSource -DestPath $destBase -DestLabel "target [$($t.Label)]" -CanonicalSourceRoots $CanonicalSourceRoots

    $destScriptsDir = Combine-Paths @($destBase, 'scripts')
    Assert-NoReparsePointAncestors -RawPath $destScriptsDir
    Assert-NoOverlapWithSource -DestPath $destScriptsDir -DestLabel "scripts [$($t.Label)]" -CanonicalSourceRoots $CanonicalSourceRoots
    $TargetScriptsPaths.Add([PSCustomObject]@{ Label = $t.Label; Path = $destScriptsDir })

    foreach ($skillName in $ManagedSkillMap.Keys) {
        $destSkillDir = Combine-Paths @($destBase, $skillName)
        Assert-NoReparsePointAncestors -RawPath $destSkillDir
        Assert-NoOverlapWithSource -DestPath $destSkillDir -DestLabel "skill [$skillName]" -CanonicalSourceRoots $CanonicalSourceRoots

        foreach ($sf in $ManagedSkillMap[$skillName]) {
            $destFile = Combine-Paths @($destSkillDir, $sf.RelativePath)
            Assert-NoReparsePointAncestors -RawPath $destFile -AllowLeafFile
            $destAttr = Get-PathAttributesSafe -LiteralPath $destFile
            if ($null -ne $destAttr -and (($destAttr -band [System.IO.FileAttributes]::Directory) -ne 0)) {
                throw "Refusing to overwrite directory with managed file: $destFile"
            }
            $PlannedOps.Add([PSCustomObject]@{
                TargetLabel = $t.Label
                Category    = 'skill'
                Source      = $sf.FullName
                Destination = $destFile
                Exists      = ($null -ne $destAttr)
            })
        }
    }

    foreach ($sc in $ManagedScripts) {
        $destFile = Combine-Paths @($destScriptsDir, $sc.RelativePath)
        Assert-NoReparsePointAncestors -RawPath $destFile -AllowLeafFile
        $destAttr = Get-PathAttributesSafe -LiteralPath $destFile
        if ($null -ne $destAttr -and (($destAttr -band [System.IO.FileAttributes]::Directory) -ne 0)) {
            throw "Refusing to overwrite directory with managed script: $destFile"
        }
        $PlannedOps.Add([PSCustomObject]@{
            TargetLabel = $t.Label
            Category    = 'script'
            Source      = $sc.FullName
            Destination = $destFile
            Exists      = ($null -ne $destAttr)
        })
    }
}

if ($WithCommands) {
    Assert-NoReparsePointAncestors -RawPath $CommandsDestDir
    $CommandsDestFull = [System.IO.Path]::GetFullPath($CommandsDestDir)
    Assert-NoOverlapWithSource -DestPath $CommandsDestFull -DestLabel 'claude-commands' -CanonicalSourceRoots $CanonicalSourceRoots

    foreach ($cf in $ManagedCommands) {
        $destCmd = Combine-Paths @($CommandsDestFull, $cf.Name)
        Assert-NoReparsePointAncestors -RawPath $destCmd -AllowLeafFile
        $destAttr = Get-PathAttributesSafe -LiteralPath $destCmd
        if ($null -ne $destAttr -and (($destAttr -band [System.IO.FileAttributes]::Directory) -ne 0)) {
            throw "Refusing to overwrite directory with managed command: $destCmd"
        }
        $PlannedOps.Add([PSCustomObject]@{
            TargetLabel = 'commands'
            Category    = 'command'
            Source      = $cf.FullName
            Destination = $destCmd
            Exists      = ($null -ne $destAttr)
        })
    }
}

# --- Phase 3: Evaluate Skip / Conflict / Copy Plan ---

$ModeLabel = if ($DryRun) { 'DRY-RUN (no files will be written)' } else { 'INSTALL' }
Write-Output "=== OSS Contributor Council Local Installer [$ModeLabel] ==="
Write-Output "Source repo : $RepoRoot"
Write-Output "Targets     : $(($Targets | ForEach-Object { "$($_.Label)=$($_.Path)" }) -join ', ')"
Write-Output "Force       : $Force"
Write-Output "WithCommands: $WithCommands"
Write-Output ''

$WriteOps = New-Object System.Collections.Generic.List[object]
$CurrentSection = ''

foreach ($op in $PlannedOps) {
    if ($op.TargetLabel -ne $CurrentSection) {
        if ($CurrentSection -ne '') {
            Write-Output ''
        }
        $CurrentSection = $op.TargetLabel
        if ($CurrentSection -eq 'commands') {
            Write-Output "--- Optional Claude Commands: $([System.IO.Path]::GetFullPath($CommandsDestDir)) ---"
        } else {
            $tObj = $Targets | Where-Object { $_.Label -eq $CurrentSection } | Select-Object -First 1
            Write-Output "--- Target [$($tObj.Label)]: $([System.IO.Path]::GetFullPath($tObj.Path)) ---"
        }
    }

    if ($op.Exists -and -not $Force) {
        $same = Test-FilesIdentical -PathA $op.Source -PathB $op.Destination
        if ($same) {
            Write-Output "[SKIP]     $($op.Destination) (identical; already up to date)"
        } else {
            Write-Output "[CONFLICT] $($op.Destination) (differs from source; re-run with -Force to overwrite)"
            $ConflictCount++
        }
        $SkippedCount++
        continue
    }

    if ($DryRun) {
        $verb = if ($op.Exists) { 'overwrite' } else { 'copy' }
        Write-Output "[DRY-RUN]  $verb $($op.Source) -> $($op.Destination)"
    }
    $WriteOps.Add($op)
}

# --- Phase 4: Staged Copy, Hash Verification, and Managed-Files-Only Write ---

$InstalledCount = 0
if (-not $DryRun -and $WriteOps.Count -gt 0) {
    $StageDir = Combine-Paths @([System.IO.Path]::GetTempPath(), ('oss-council-stage-' + [guid]::NewGuid().ToString('N')))
    [System.IO.Directory]::CreateDirectory($StageDir) | Out-Null
    try {
        $StagedList = New-Object System.Collections.Generic.List[object]
        $idx = 0
        foreach ($op in $WriteOps) {
            $stagedFile = Combine-Paths @($StageDir, ("item-{0:D4}.bin" -f $idx))
            Copy-Item -LiteralPath $op.Source -Destination $stagedFile -Force
            if (-not (Test-FilesIdentical -PathA $op.Source -PathB $stagedFile)) {
                throw "Staging verification failed (SHA-256 mismatch) for $($op.Source)"
            }
            $StagedList.Add([PSCustomObject]@{ Op = $op; StagedPath = $stagedFile })
            $idx++
        }

        foreach ($entry in $StagedList) {
            $op = $entry.Op
            $destParent = [System.IO.Path]::GetDirectoryName($op.Destination)
            Assert-NoReparsePointAncestors -RawPath $destParent
            if ($null -eq (Get-PathAttributesSafe -LiteralPath $destParent)) {
                [System.IO.Directory]::CreateDirectory($destParent) | Out-Null
            }
            Assert-NoReparsePointAncestors -RawPath $op.Destination -AllowLeafFile
            Copy-Item -LiteralPath $entry.StagedPath -Destination $op.Destination -Force
            $tag = if ($op.Exists) { '[OVERWRITE]' } else { '[COPY]    ' }
            Write-Output "$tag $($op.Source) -> $($op.Destination)"
            $InstalledCount++
        }
    } finally {
        if (Test-Path -LiteralPath $StageDir) {
            Remove-Item -LiteralPath $StageDir -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}

Write-Output ''
if (-not $WithCommands -and $ManagedCommands.Count -gt 0) {
    Write-Output "[INFO] Optional Claude Code slash commands available ($($ManagedCommands.Count) files in .claude\commands\oss-*.md)."
    Write-Output "       Re-run with -WithCommands to copy them into $([System.IO.Path]::GetFullPath($CommandsDestDir))"
    Write-Output ''
}

$ToolsHeading = if ($DryRun) { 'Trusted scripts path ($TOOLS) [planned]:' } else { 'Trusted scripts path ($TOOLS):' }
Write-Output $ToolsHeading
foreach ($tp in $TargetScriptsPaths) {
    Write-Output "  [$($tp.Label)] $($tp.Path)"
}
Write-Output ''

if ($DryRun) {
    Write-Output "Dry-run complete: $($WriteOps.Count) file operation(s) planned, $SkippedCount skipped ($ConflictCount conflict(s)). Zero files modified."
} else {
    Write-Output "Install complete: $InstalledCount file(s) installed, $SkippedCount skipped ($ConflictCount conflict(s)). Unrelated user files preserved; no system configs or hooks modified."
}
