#!/usr/bin/env python3
"""Verify an exact asset manifest, a gzip tar against Git, or a GitHub release.

Use a static checkout and a trusted PATH. No archive member is extracted.
Checksums measure integrity, not publisher identity. Exit 0 for pass, 2 for
unsafe input or mismatch, 1 for usage, I/O or an unavailable verifier.
"""

import argparse
from contextlib import contextmanager
import fnmatch
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tarfile
from threading import Timer
import unicodedata
import zlib


MAX_ENTRIES = 100_000
MAX_FILE = 256 * 1024 ** 2
MAX_STREAM = 2 * 1024 ** 3
MAX_NAMES = 32 * 1024 ** 2
MAX_EXTENSION = 64 * 1024
MAX_DIAGNOSTIC = 8192
CHUNK = 128 * 1024
BLOCK = tarfile.BLOCKSIZE
ZERO = bytes(BLOCK)
DEVICE = re.compile(r"^(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9\u00b9\u00b2\u00b3]) *(?:\.|$)", re.I)
GIT = ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
       "--no-replace-objects"]


class Unsafe(ValueError):
    """An integrity check failed. Only fixed descriptions are rendered."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: {message}\n")


def valid_path(name):
    parts = name.split("/")
    if (len(name) > 4096 or len(parts) > 128 or
            re.search(r'[\x00-\x1f\x7f<>:"\\|?*\ud800-\udfff]', name) or
            any(not p or p.endswith((".", " ")) or DEVICE.match(p)
                for p in parts)):
        raise Unsafe("unsafe or ambiguous path")
    return name


class Names:
    """Reject aliases, duplicate members and conflicts between files and dirs."""

    def __init__(self):
        self.entries = set()
        self.nodes = {}
        self.total = 0

    def add(self, name, directory=False):
        # A tar of "." may also contain an explicit root directory.
        if not (directory and name == "."):
            name = valid_path(name.removeprefix("./"))
        if len(self.entries) >= MAX_ENTRIES:
            raise Unsafe("path budget exceeded")
        if name in self.entries:
            raise Unsafe("duplicate entry")
        self.entries.add(name)
        parts = name.split("/")
        for i in range(1, len(parts) + 1):
            path = "/".join(parts[:i])
            key = unicodedata.normalize("NFC", path).casefold()
            entry = (path, i < len(parts) or directory)
            if key not in self.nodes:
                self.total += len(path)
                if self.total > MAX_NAMES or len(self.nodes) >= MAX_ENTRIES * 2:
                    raise Unsafe("path budget exceeded")
            if self.nodes.setdefault(key, entry) != entry:
                raise Unsafe("ambiguous path or file/directory conflict")
        return name


def regular(info):
    return (stat.S_ISREG(info.st_mode) and
            not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def verify_checksums(manifest, folder):
    if not regular(manifest.lstat()) or manifest.stat().st_size > MAX_NAMES:
        raise Unsafe("invalid or oversized manifest")
    expected = {}
    names = Names()
    for line in manifest.read_text(encoding="utf-8-sig").split("\n"):
        if not line:
            continue
        match = re.fullmatch(r"([0-9A-Fa-f]{64})(?: [ *]|[ \t])(.+)", line)
        if match:
            digest, name = match.groups()
        else:
            bsd = re.fullmatch(r"SHA256 \((.+)\) = ([0-9A-Fa-f]{64})", line)
            if not bsd:
                raise Unsafe("malformed SHA-256 entry")
            name, digest = bsd.groups()
        name = names.add(name)
        expected[name] = digest.lower()
    if not expected:
        raise Unsafe("empty manifest")

    # Enumerate actual names instead of resolving untrusted manifest paths.
    # An exact inventory detects unlisted assets and preserves case on Windows.
    issues = []
    actual = Names()
    pending = [folder]
    while pending:
        for path in sorted(pending.pop().iterdir()):
            info = path.lstat()
            name = path.relative_to(folder).as_posix()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise Unsafe("linked asset")
            if stat.S_ISDIR(info.st_mode):
                actual.add(name, True)
                pending.append(path)
                continue
            if not regular(info):
                raise Unsafe("special asset")
            if path == manifest:
                continue
            actual.add(name)
            wanted = expected.pop(name, None)
            if wanted is None:
                issues.append(("unlisted", name))
                continue
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                while data := stream.read(CHUNK):
                    digest.update(data)
            if digest.hexdigest() != wanted:
                issues.append(("checksum", name))
    return issues + [("missing", name) for name in expected]


def pax_fields(data):
    """Read bounded POSIX length-prefixed records, rejecting alternate layouts."""
    fields = {}
    pos = 0
    while pos < len(data):
        space = data.find(b" ", pos, pos + 9)
        if space < 0 or not data[pos:space].isdigit():
            raise Unsafe("invalid PAX record")
        end = pos + int(data[pos:space])
        if end <= space + 2 or end > len(data) or data[end - 1] != 10:
            raise Unsafe("invalid PAX length")
        key, sep, value = data[space + 1:end - 1].partition(b"=")
        if not sep or key in fields or key not in {
            b"path", b"size", b"comment", b"mtime", b"ctime", b"atime",
            b"uid", b"gid", b"uname", b"gname", b"hdrcharset",
        }:
            raise Unsafe("unsupported or duplicate PAX field")
        if key == b"hdrcharset" and value.upper() not in (b"UTF-8", b"ISO-IR 10646 2000 UTF-8"):
            raise Unsafe("unsupported PAX character set")
        fields[key] = value
        pos = end
    return fields


def archive_files(source, prefix):
    """Bound *all* expanded bytes, including extension headers and padding.

    Use the stdlib header decoder one block at a time. This lets us bound PAX
    and GNU metadata before reading it, reject sparse entries, require both
    end blocks, and consume the gzip trailer so CRC errors cannot be skipped.
    """
    files = {}
    names = Names()
    remaining = MAX_STREAM
    extension = None

    def read(size):
        nonlocal remaining
        if not 0 <= size <= remaining:
            raise Unsafe("expanded archive limit exceeded")
        data = stream.read(size)
        if len(data) != size:
            raise Unsafe("truncated archive")
        remaining -= size
        return data

    def padding(size):
        if any(read(-size % BLOCK)):
            raise Unsafe("nonzero tar padding")

    if not regular(source.lstat()):
        raise Unsafe("tarball must be a regular file")
    with gzip.open(source, "rb") as stream:
        for _ in range(MAX_ENTRIES + 1):
            block = read(BLOCK)
            if block == ZERO:
                if extension is not None or read(BLOCK) != ZERO:
                    raise Unsafe("incomplete tar ending")
                while tail := stream.read(CHUNK):
                    remaining -= len(tail)
                    if remaining < 0 or any(tail):
                        raise Unsafe("unexpected trailing data")
                return files
            member = tarfile.TarInfo.frombuf(block, "utf-8", "strict")
            size = member.size
            if size < 0 or size > MAX_FILE:
                raise Unsafe("invalid or oversized member")
            if member.type in (tarfile.XGLTYPE, tarfile.XHDTYPE, tarfile.GNUTYPE_LONGNAME):
                if extension is not None or not 0 < size <= MAX_EXTENSION:
                    raise Unsafe("unsafe extended header")
                data = read(size)
                padding(size)
                if member.type == tarfile.GNUTYPE_LONGNAME:
                    extension = {b"path": data.removesuffix(b"\0")}
                else:
                    fields = pax_fields(data)
                    if member.type == tarfile.XGLTYPE:
                        if b"path" in fields or b"size" in fields:
                            raise Unsafe("global PAX path or size")
                    else:
                        extension = fields
                continue
            if member.type not in (tarfile.REGTYPE, tarfile.AREGTYPE, tarfile.DIRTYPE):
                raise Unsafe("link or special member")
            if member.mode < 0 or member.mode & 0o6002:
                raise Unsafe("unsafe member mode")
            directory = member.type == tarfile.DIRTYPE
            name = member.name
            if extension is not None:
                if b"path" in extension:
                    name = extension[b"path"].decode("utf-8")
                if b"size" in extension:
                    value = extension[b"size"]
                    if not value.isdigit() or len(value) > 12 or int(value) != size:
                        raise Unsafe("ambiguous PAX size")
                extension = None
            if directory:
                name = name.removesuffix("/")
                if size:
                    raise Unsafe("nonempty directory member")
            name = names.add(name, directory)
            if directory and name == ".":
                continue
            if prefix:
                if directory and (name == prefix or prefix.startswith(name + "/")):
                    continue
                if not name.startswith(prefix + "/"):
                    raise Unsafe("member outside strip prefix")
                name = name[len(prefix) + 1:]
            if directory:
                continue
            digest = hashlib.sha256()
            left = size
            while left:
                chunk = read(min(CHUNK, left))
                digest.update(chunk)
                left -= len(chunk)
            padding(size)
            files[name] = (digest.hexdigest(), member.mode & 0o111)
    raise Unsafe("archive member limit exceeded")


def git_env(repo):
    # Ignore inherited repository overrides, replace refs, global configuration
    # and transports (including lazy fetches from a partial clone).
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", GIT_ALLOW_PROTOCOL="",
               GIT_NO_LAZY_FETCH="1", GIT_CEILING_DIRECTORIES=str(repo.parent))
    return env


@contextmanager
def timed_process(args, timeout, **kwargs):
    """Bound blocking pipe reads as well as the wait for process exit."""
    with subprocess.Popen(args, **kwargs) as proc:
        timer = Timer(timeout, proc.kill)
        timer.start()
        try:
            yield proc
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()


def blob_hashes(repo, sizes):
    hashes = {}
    if not sizes:
        return hashes
    # Request one object at a time so neither pipe can fill while we write.
    with timed_process([*GIT, "-C", str(repo), "cat-file", "--batch"], 120,
                       env=git_env(repo), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL) as proc:
        for oid, size in sizes.items():
            proc.stdin.write(oid + b"\n")
            proc.stdin.flush()
            expected = oid + b" blob " + str(size).encode("ascii") + b"\n"
            if proc.stdout.readline(128) != expected:
                raise RuntimeError("unexpected Git batch header")
            digest = hashlib.sha256()
            left = size
            while left:
                chunk = proc.stdout.read(min(CHUNK, left))
                if not chunk:
                    raise RuntimeError("truncated Git blob")
                digest.update(chunk)
                left -= len(chunk)
            if proc.stdout.read(1) != b"\n":
                raise RuntimeError("invalid Git batch delimiter")
            hashes[oid] = digest.hexdigest()
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Git batch failed")
    return hashes


def verify_tarball(source, repo, ref, prefix, extra):
    if not re.fullmatch(r"[\w][\w./+-]*", ref) or ".." in ref:
        raise Unsafe("invalid Git reference")
    if prefix:
        prefix = valid_path(prefix.removesuffix("/"))
    files = archive_files(source, prefix)
    listing = subprocess.run([*GIT, "-C", str(repo), "ls-tree", "-r", "-z", "-l",
                              "--full-tree", ref, "--"], env=git_env(repo), check=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, timeout=60).stdout
    issues = []
    names = Names()
    sizes = {}
    comparisons = []
    total = 0
    for row in listing.split(b"\0"):
        if not row:
            continue
        header, raw_path = row.split(b"\t", 1)
        mode, kind, oid, size = header.split()
        name = raw_path.decode("utf-8")
        if names.add(name) != name:
            raise Unsafe("noncanonical Git path")
        if kind != b"blob" or mode not in (b"100644", b"100755"):
            raise Unsafe("unsupported Git entry (link or submodule)")
        found = files.pop(name, None)
        if found is None:
            issues.append(("missing", name))
            continue
        if oid not in sizes:
            size = int(size)
            total += size
            if not 0 <= size <= MAX_FILE or total > MAX_STREAM:
                raise Unsafe("Git blob limit exceeded")
            sizes[oid] = size
        comparisons.append((name, oid, found[0]))
        if int(mode, 8) & 0o111 != found[1]:
            issues.append(("executable", name))
    hashes = blob_hashes(repo, sizes)
    issues.extend(("content", name) for name, oid, digest in comparisons if hashes[oid] != digest)
    issues.extend(("extra", name) for name in files
                  if not any(fnmatch.fnmatchcase(name, pattern) for pattern in extra))
    return issues


def verify_github(repo, tag):
    if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+", repo)
            or repo.split("/")[1] in (".", "..") or not tag or tag.startswith("-")
            or re.search(r"[\s\x00-\x1f\x7f-\x9f]", tag)):
        raise Unsafe("invalid GitHub repository or tag")
    with timed_process(["gh", "release", "verify", "--repo", repo, "--", tag], 120,
                       env={**os.environ, "GH_PROMPT_DISABLED": "1"},
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.PIPE) as proc:
        diagnostic = proc.stderr.read(MAX_DIAGNOSTIC + 1).lower()
        if len(diagnostic) > MAX_DIAGNOSTIC:
            raise RuntimeError("oversized verifier diagnostic")
        status = proc.wait()
    if status == 0:
        return []
    # gh uses exit 1 for both verification and operational errors. Only
    # recognized verification failures are evidence against the release.
    unavailable = re.search(
        rb"unknown (?:command|flag)|not logged in|gh auth login|authentication|unauthorized"
        rb"|auth required|bad credentials|forbidden|rate limit"
        rb"|http [45]\d\d|dial tcp|timeout|timed out|connection|network|no such host|tls handshake",
        diagnostic)
    failed = re.search(
        rb"failed to verify attestations?|verification failed|invalid (?:attestation|signature)"
        rb"|(?:no|duplicate) attestations? found|error parsing attestations?|attestation mismatch",
        diagnostic)
    if status != 1 or unavailable or not failed:
        raise RuntimeError("release verifier unavailable")
    return [("release not verified", tag)]


def main(argv=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--checksums", type=Path, help="sha256sum or BSD SHA256 manifest")
    mode.add_argument("--tarball", type=Path)
    mode.add_argument("--gh-verify", action="store_true")
    parser.add_argument("--dir", type=Path, help="asset directory (exact inventory)")
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--ref")
    parser.add_argument("--strip-prefix", default="")
    parser.add_argument("--allow-extra", action="append", default=[], metavar="GLOB")
    parser.add_argument("--gh-repo", metavar="OWNER/REPO")
    parser.add_argument("--tag")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if (bool(args.checksums) != bool(args.dir) or
            bool(args.tarball) != bool(args.repo) or bool(args.tarball) != bool(args.ref) or
            (not args.tarball and (args.strip_prefix or args.allow_extra)) or
            args.gh_verify != bool(args.gh_repo) or args.gh_verify != bool(args.tag)):
        parser.error("supply all and only the options for one verification mode")
    status = 2
    try:
        if args.checksums:
            manifest = args.checksums.parent.resolve(strict=True) / args.checksums.name
            issues = verify_checksums(manifest, args.dir.resolve(strict=True))
        elif args.tarball:
            issues = verify_tarball(args.tarball, args.repo.resolve(strict=True), args.ref,
                                    args.strip_prefix, args.allow_extra)
        else:
            issues = verify_github(args.gh_repo, args.tag)
        if not issues:
            status = 0
    except Unsafe as exc:
        issues = [(str(exc), "")]
    except (ValueError, EOFError, tarfile.TarError, gzip.BadGzipFile, zlib.error, OverflowError):
        issues = [("malformed archive, manifest or Git data", "")]
    except (OSError, subprocess.SubprocessError, RuntimeError):
        status = 1
        issues = [("verification incomplete (I/O or command failure)", "")]
    result = [{"rule": rule, "file": name} for rule, name in sorted(issues)]
    if args.json:
        print(json.dumps({"ok": status == 0, "findings": result}, sort_keys=True))
    else:
        print(("PASS", "ERROR", "FAIL")[status])
        for item in result:
            print(item["rule"], json.dumps(item["file"]))
    return status


if __name__ == "__main__":
    sys.exit(main())
