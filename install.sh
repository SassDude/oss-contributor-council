#!/usr/bin/env bash
# Clean, zero-network local installer for OSS Contributor Council skills and helper scripts.
# Copies required skills/oss-* directories and scripts/ files from this repository into a target
# skill directory, and optionally copies .claude/commands/oss-*.md into "$HOME/.claude/commands/".
#
# Safety guarantees:
#   - Zero network calls (strictly local filesystem copies from this repository).
#   - Never mutates system configs, shell profiles, or harness settings files.
#   - Never installs hooks silently.
#   - Validates an explicit required manifest (5 skills + references + 6 scripts) before planning.
#   - Walks every ancestor component of source and destination paths and refuses symlinks or
#     broken links (including in --dry-run mode), propagating traversal errors.
#   - Refuses any destination that equals, contains, or is inside the source repository
#     (including canonical aliases, enforced in --dry-run mode as well).
#   - Stages and validates copies in a temp directory, then overwrites ONLY managed files on
#     --force upgrades so unrelated user files in destination directories survive intact.
#   - Skips existing files unless --force is given, reporting differing pre-existing files as conflicts.

set -euo pipefail

TARGET="claude"
WITH_COMMANDS=0
DRY_RUN=0
FORCE=0

# Explicit required manifest shared with install.ps1
REQUIRED_SKILLS=(
  "oss-backlog-triage"
  "oss-council"
  "oss-security-audit"
  "oss-skill-evolver"
  "oss-surgical-pr"
)

REQUIRED_SKILL_FILES=(
  "oss-backlog-triage/SKILL.md"
  "oss-backlog-triage/references/triage-schemas.md"
  "oss-council/SKILL.md"
  "oss-council/references/council-protocol.md"
  "oss-security-audit/SKILL.md"
  "oss-security-audit/references/fp-gate-and-router.md"
  "oss-skill-evolver/SKILL.md"
  "oss-skill-evolver/references/evolver-loop.md"
  "oss-surgical-pr/SKILL.md"
  "oss-surgical-pr/references/pr-gates-and-maintenance.md"
)

REQUIRED_SCRIPTS=(
  "canary_preflight.py"
  "dedup_comments.py"
  "eval_runner.py"
  "snapshot_github.py"
  "verify_release.py"
  "vet_tree.py"
)

REQUIRED_COMMANDS=(
  "oss-council.md"
  "oss-disprove.md"
  "oss-security.md"
  "oss-surgical-pr.md"
  "oss-triage.md"
)

usage() {
  cat <<'EOF'
OSS Contributor Council - Local Skill Installer (macOS / Linux / Git Bash)

Usage:
  ./install.sh [--target <claude|codex|agents|all|custom-path>] [--with-commands] [--dry-run] [--force] [--help]

Options:
  -t, --target <val>   Target skill directory preset or custom path (default: claude)
                         claude  -> "$HOME/.claude/skills"
                         codex   -> "$HOME/.codex/skills"
                         agents  -> "$HOME/.agents/skills"
                         all     -> installs into claude, codex, and agents
                         <path>  -> installs into <path>
  --with-commands      Also copy .claude/commands/oss-*.md into "$HOME/.claude/commands/"
  --dry-run            Run all preflights and print planned operations without writing any files
  --force              Overwrite existing managed skill, script, and command files (preserves user files)
  -h, --help           Show this help message

Safety Guarantees:
  - Zero network calls; validates an explicit manifest of 5 skills + references + 6 scripts.
  - Never mutates system configs, profiles, or harness settings, and never installs hooks.
  - Rejects symlinks across all ancestor components (source and destination) including --dry-run.
  - Rejects self-install or overlapping source/destination trees (even in --dry-run).
  - Stages and byte-verifies files before copying; never deletes unrelated user files.
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    -t|--target)
      if [ "$#" -lt 2 ] || [ -z "$2" ]; then
        printf 'Error: %s requires a non-empty argument.\n' "$1" >&2
        exit 2
      fi
      TARGET="$2"
      shift 2
      ;;
    --target=*)
      TARGET="${1#*=}"
      if [ -z "$TARGET" ]; then
        printf 'Error: --target requires a non-empty argument.\n' >&2
        exit 2
      fi
      shift
      ;;
    --with-commands)
      WITH_COMMANDS=1
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --force)
      FORCE=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      printf 'Error: unknown option: %s\n\n' "$1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [ -z "${HOME:-}" ]; then
  printf 'Error: HOME environment variable is not set.\n' >&2
  exit 1
fi

OS_NAME="$(uname -s 2>/dev/null || printf 'unknown')"
IS_WINDOWS_BASH=0
IS_CASE_INSENSITIVE_FS=0
case "$OS_NAME" in
  MINGW*|MSYS*|CYGWIN*)
    IS_WINDOWS_BASH=1
    IS_CASE_INSENSITIVE_FS=1
    ;;
  Darwin)
    IS_CASE_INSENSITIVE_FS=1
    ;;
esac

normalize_slashes() {
  local raw="$1"
  if [ "$IS_WINDOWS_BASH" -eq 1 ]; then
    raw="${raw//\\//}"
  fi
  printf '%s' "$raw"
}

should_ignore_name() {
  local name="$1"
  case "$name" in
    .*|__pycache__|Thumbs.db|*.pyc|*.pyo)
      return 0
      ;;
  esac
  return 1
}

should_ignore_relpath() {
  local rel="$1"
  local seg
  local -a segs=()
  IFS='/' read -r -a segs <<< "$rel"
  if [ "${#segs[@]}" -eq 0 ]; then
    return 1
  fi
  for seg in "${segs[@]}"; do
    if should_ignore_name "$seg"; then
      return 0
    fi
  done
  return 1
}

# Walk every path component from root to leaf BEFORE collapsing ".." so symlinks/junctions
# (including broken links and symlink parents of non-existent children) are always rejected.
assert_no_symlink_ancestors() {
  local raw="$1"
  local allow_leaf_file="${2:-0}"

  if [ -z "$raw" ]; then
    printf 'Error: empty path encountered during symlink validation.\n' >&2
    exit 1
  fi

  local p
  p="$(normalize_slashes "$raw")"

  local anchored
  if [[ "$p" == /* ]]; then
    anchored="$p"
  elif [ "$IS_WINDOWS_BASH" -eq 1 ] && [[ "$p" =~ ^[A-Za-z]:/ ]]; then
    anchored="$p"
  elif [ "$IS_WINDOWS_BASH" -eq 1 ] && [[ "$p" =~ ^[A-Za-z]:$ ]]; then
    anchored="$p/"
  else
    anchored="$(pwd -L)/$p"
  fi

  local root="/"
  local rest=""
  if [ "$IS_WINDOWS_BASH" -eq 1 ] && [[ "$anchored" =~ ^([A-Za-z]:)/(.*)$ ]]; then
    root="${BASH_REMATCH[1]}/"
    rest="${BASH_REMATCH[2]}"
  elif [[ "$anchored" == //* ]] && [[ "$anchored" =~ ^//([^/]+)/([^/]+)(.*)$ ]]; then
    root="//${BASH_REMATCH[1]}/${BASH_REMATCH[2]}"
    rest="${BASH_REMATCH[3]#/}"
  else
    root="/"
    rest="${anchored#/}"
  fi

  if [ -L "$root" ]; then
    printf 'Error: refusing to traverse symlink root: %s (from %s)\n' "$root" "$raw" >&2
    exit 1
  fi

  local -a raw_segs=()
  local -a stack=()
  IFS='/' read -r -a raw_segs <<< "$rest"

  local total="${#raw_segs[@]}"
  local idx seg cur joined last_idx
  last_idx=$((total - 1))

  # Find actual last non-empty segment index for leaf-file check
  local effective_last=-1
  for ((idx = 0; idx < total; idx++)); do
    if [ -n "${raw_segs[$idx]}" ] && [ "${raw_segs[$idx]}" != "." ]; then
      effective_last=$idx
    fi
  done

  for ((idx = 0; idx < total; idx++)); do
    seg="${raw_segs[$idx]}"
    if [ -z "$seg" ] || [ "$seg" = "." ]; then
      continue
    fi
    if [ "$seg" = ".." ]; then
      if [ "${#stack[@]}" -gt 0 ]; then
        unset 'stack[${#stack[@]}-1]'
        stack=("${stack[@]}")
      fi
      if [ "${#stack[@]}" -eq 0 ]; then
        cur="$root"
      else
        joined="$(IFS='/'; printf '%s' "${stack[*]}")"
        cur="${root%/}/$joined"
      fi
      if [ -L "$cur" ]; then
        printf 'Error: refusing to traverse symlink component: %s (from %s)\n' "$cur" "$raw" >&2
        exit 1
      fi
      continue
    fi

    stack+=("$seg")
    joined="$(IFS='/'; printf '%s' "${stack[*]}")"
    cur="${root%/}/$joined"

    if [ -L "$cur" ]; then
      printf 'Error: refusing to traverse symlink component: %s (from %s)\n' "$cur" "$raw" >&2
      exit 1
    fi

    if [ -e "$cur" ] && [ ! -d "$cur" ]; then
      if [ "$idx" -lt "$effective_last" ]; then
        printf 'Error: non-directory ancestor encountered in path: %s (from %s)\n' "$cur" "$raw" >&2
        exit 1
      fi
      if [ "$allow_leaf_file" -eq 0 ]; then
        printf 'Error: expected directory path, found existing file: %s\n' "$cur" >&2
        exit 1
      fi
    fi
  done
}

# Portable canonicalization (works even when destination leaf does not exist yet)
canonicalize_path() {
  local raw="$1"
  local p
  p="$(normalize_slashes "$raw")"

  local anchored
  if [[ "$p" == /* ]]; then
    anchored="$p"
  elif [ "$IS_WINDOWS_BASH" -eq 1 ] && [[ "$p" =~ ^[A-Za-z]:/ ]]; then
    anchored="$p"
  elif [ "$IS_WINDOWS_BASH" -eq 1 ] && [[ "$p" =~ ^[A-Za-z]:$ ]]; then
    anchored="$p/"
  else
    anchored="$(pwd -L)/$p"
  fi

  local root="/"
  local rest=""
  if [ "$IS_WINDOWS_BASH" -eq 1 ] && [[ "$anchored" =~ ^([A-Za-z]:)/(.*)$ ]]; then
    root="${BASH_REMATCH[1]}/"
    rest="${BASH_REMATCH[2]}"
  elif [[ "$anchored" == //* ]] && [[ "$anchored" =~ ^//([^/]+)/([^/]+)(.*)$ ]]; then
    root="//${BASH_REMATCH[1]}/${BASH_REMATCH[2]}"
    rest="${BASH_REMATCH[3]#/}"
  else
    root="/"
    rest="${anchored#/}"
  fi

  local -a segs=()
  local -a clean=()
  IFS='/' read -r -a segs <<< "$rest"
  local seg
  for seg in "${segs[@]}"; do
    if [ -z "$seg" ] || [ "$seg" = "." ]; then
      continue
    elif [ "$seg" = ".." ]; then
      if [ "${#clean[@]}" -gt 0 ]; then
        unset 'clean[${#clean[@]}-1]'
        clean=("${clean[@]}")
      fi
    else
      clean+=("$seg")
    fi
  done

  local abs
  if [ "${#clean[@]}" -eq 0 ]; then
    abs="$root"
  else
    local joined
    joined="$(IFS='/'; printf '%s' "${clean[*]}")"
    abs="${root%/}/$joined"
  fi

  local probe="$abs"
  local suffix=""
  local base parent
  while [ ! -d "$probe" ]; do
    base="$(basename -- "$probe")"
    parent="$(dirname -- "$probe")"
    if [ "$parent" = "$probe" ]; then
      break
    fi
    if [ -n "$suffix" ]; then
      suffix="$base/$suffix"
    else
      suffix="$base"
    fi
    probe="$parent"
  done

  local real_parent="$probe"
  if [ -d "$probe" ]; then
    real_parent="$(cd -P -- "$probe" && pwd -P)"
  fi

  if [ -z "$suffix" ]; then
    printf '%s' "$real_parent"
  elif [ "$real_parent" = "/" ]; then
    printf '/%s' "$suffix"
  else
    printf '%s/%s' "${real_parent%/}" "$suffix"
  fi
}

paths_overlap() {
  local a="$1"
  local b="$2"
  if [ "$IS_CASE_INSENSITIVE_FS" -eq 1 ]; then
    a="$(printf '%s' "$a" | tr '[:upper:]' '[:lower:]')"
    b="$(printf '%s' "$b" | tr '[:upper:]' '[:lower:]')"
  fi
  if [ "$a" != "/" ]; then
    a="${a%/}"
  fi
  if [ "$b" != "/" ]; then
    b="${b%/}"
  fi
  if [ "$a" = "$b" ] || [ "$a" = "/" ] || [ "$b" = "/" ]; then
    return 0
  fi
  case "$a" in
    "$b"/*) return 0 ;;
  esac
  case "$b" in
    "$a"/*) return 0 ;;
  esac
  return 1
}

assert_no_overlap_with_source() {
  local dest="$1"
  local label="$2"
  local canon_dest src_root
  canon_dest="$(canonicalize_path "$dest")"
  for src_root in "${CANON_SOURCE_ROOTS[@]}"; do
    if paths_overlap "$canon_dest" "$src_root"; then
      printf "Error: refusing self-install / overlapping path: destination %s ('%s') overlaps source path ('%s').\n" \
        "$label" "$canon_dest" "$src_root" >&2
      exit 1
    fi
  done
}

assert_no_symlinks_in_tree() {
  local root="$1"
  assert_no_symlink_ancestors "$root" 0
  local found first_link
  if ! found="$(find -P "$root" -type l -print)"; then
    printf 'Error: failed to traverse directory while checking symlinks: %s\n' "$root" >&2
    exit 1
  fi
  if [ -n "$found" ]; then
    first_link="$(printf '%s\n' "$found" | sed -n '1p')"
    printf 'Error: refusing to traverse or copy symlink inside tree: %s\n' "$first_link" >&2
    exit 1
  fi
}

expand_tilde() {
  local raw="$1"
  case "$raw" in
    "~")
      printf '%s\n' "$HOME"
      ;;
    "~/"*)
      printf '%s/%s\n' "$HOME" "${raw#\~/}"
      ;;
    *)
      printf '%s\n' "$raw"
      ;;
  esac
}

# --- Phase 1: Source Path Validation & Explicit Manifest Preflight ---

RAW_SCRIPT_DIR="$(dirname -- "${BASH_SOURCE[0]}")"
assert_no_symlink_ancestors "$RAW_SCRIPT_DIR" 0
SCRIPT_DIR="$(cd -P -- "$RAW_SCRIPT_DIR" && pwd -P)"
REPO_ROOT="$SCRIPT_DIR"
SKILLS_SRC="$REPO_ROOT/skills"
SCRIPTS_SRC="$REPO_ROOT/scripts"
COMMANDS_SRC="$REPO_ROOT/.claude/commands"

assert_no_symlink_ancestors "$SKILLS_SRC" 0
assert_no_symlink_ancestors "$SCRIPTS_SRC" 0
if [ "$WITH_COMMANDS" -eq 1 ]; then
  assert_no_symlink_ancestors "$COMMANDS_SRC" 0
fi

MISSING_ITEMS=()

for skill_name in "${REQUIRED_SKILLS[@]}"; do
  skill_dir="$SKILLS_SRC/$skill_name"
  if [ ! -d "$skill_dir" ]; then
    MISSING_ITEMS+=("skills/$skill_name/")
    continue
  fi
  assert_no_symlinks_in_tree "$skill_dir"
done

for req_rel in "${REQUIRED_SKILL_FILES[@]}"; do
  req_file="$SKILLS_SRC/$req_rel"
  assert_no_symlink_ancestors "$req_file" 1
  if [ ! -f "$req_file" ]; then
    MISSING_ITEMS+=("skills/$req_rel")
  fi
done

if [ ! -d "$SCRIPTS_SRC" ]; then
  MISSING_ITEMS+=("scripts/")
else
  for script_name in "${REQUIRED_SCRIPTS[@]}"; do
    sp="$SCRIPTS_SRC/$script_name"
    assert_no_symlink_ancestors "$sp" 1
    if [ ! -f "$sp" ]; then
      MISSING_ITEMS+=("scripts/$script_name")
    fi
  done
fi

AVAILABLE_COMMANDS=()
if [ "$WITH_COMMANDS" -eq 1 ]; then
  if [ ! -d "$COMMANDS_SRC" ]; then
    MISSING_ITEMS+=(".claude/commands/")
  else
    for cmd_name in "${REQUIRED_COMMANDS[@]}"; do
      cp_file="$COMMANDS_SRC/$cmd_name"
      assert_no_symlink_ancestors "$cp_file" 1
      if [ ! -f "$cp_file" ]; then
        MISSING_ITEMS+=(".claude/commands/$cmd_name")
      else
        AVAILABLE_COMMANDS+=("$cmd_name")
      fi
    done
  fi
elif [ -d "$COMMANDS_SRC" ] && [ ! -L "$COMMANDS_SRC" ]; then
  for cmd_name in "${REQUIRED_COMMANDS[@]}"; do
    cp_file="$COMMANDS_SRC/$cmd_name"
    if [ -f "$cp_file" ] && [ ! -L "$cp_file" ]; then
      AVAILABLE_COMMANDS+=("$cmd_name")
    fi
  done
fi

if [ "${#MISSING_ITEMS[@]}" -gt 0 ]; then
  printf 'Error: incomplete source pack; missing required manifest item(s): %s\n' "${MISSING_ITEMS[*]}" >&2
  exit 1
fi

# Collect all non-ignored managed files for each required skill
SKILL_SRC_FILES=()
SKILL_REL_TARGETS=()
for skill_name in "${REQUIRED_SKILLS[@]}"; do
  skill_dir="$SKILLS_SRC/$skill_name"
  tmp_list=()
  while IFS= read -r -d '' item; do
    rel="${item#"$skill_dir"/}"
    if ! should_ignore_relpath "$rel"; then
      tmp_list+=("$rel")
    fi
  done < <(find -P "$skill_dir" -type f -print0)

  if [ "${#tmp_list[@]}" -gt 0 ]; then
    while IFS= read -r sorted_rel; do
      [ -n "$sorted_rel" ] || continue
      SKILL_SRC_FILES+=("$skill_dir/$sorted_rel")
      SKILL_REL_TARGETS+=("$skill_name/$sorted_rel")
    done < <(printf '%s\n' "${tmp_list[@]}" | LC_ALL=C sort)
  fi
done

# --- Phase 2: Target Validation, Ancestor Walk & Self-Install / Overlap Preflight ---

CANON_SOURCE_ROOTS=(
  "$(canonicalize_path "$REPO_ROOT")"
  "$(canonicalize_path "$SKILLS_SRC")"
  "$(canonicalize_path "$SCRIPTS_SRC")"
  "$(canonicalize_path "$COMMANDS_SRC")"
)

TARGET_LABELS=()
TARGET_PATHS=()

TARGET_LOWER="$(printf '%s' "$TARGET" | tr '[:upper:]' '[:lower:]')"
case "$TARGET_LOWER" in
  claude)
    TARGET_LABELS+=("claude")
    TARGET_PATHS+=("$HOME/.claude/skills")
    ;;
  codex)
    TARGET_LABELS+=("codex")
    TARGET_PATHS+=("$HOME/.codex/skills")
    ;;
  agents)
    TARGET_LABELS+=("agents")
    TARGET_PATHS+=("$HOME/.agents/skills")
    ;;
  all)
    TARGET_LABELS+=("claude" "codex" "agents")
    TARGET_PATHS+=("$HOME/.claude/skills" "$HOME/.codex/skills" "$HOME/.agents/skills")
    ;;
  *)
    TARGET_LABELS+=("custom")
    TARGET_PATHS+=("$(expand_tilde "$TARGET")")
    ;;
esac

COMMANDS_DEST="$HOME/.claude/commands"

OP_LABELS=()
OP_SOURCES=()
OP_DESTS=()
OP_EXISTS=()
TARGET_SCRIPTS_LABELS=()
TARGET_SCRIPTS_PATHS=()

for i in "${!TARGET_LABELS[@]}"; do
  label="${TARGET_LABELS[$i]}"
  raw_dest="${TARGET_PATHS[$i]}"
  assert_no_symlink_ancestors "$raw_dest" 0
  dest_base="$(canonicalize_path "$raw_dest")"
  TARGET_PATHS[$i]="$dest_base"
  assert_no_overlap_with_source "$dest_base" "target [$label]"

  dest_scripts="$dest_base/scripts"
  assert_no_symlink_ancestors "$dest_scripts" 0
  assert_no_overlap_with_source "$dest_scripts" "scripts [$label]"
  TARGET_SCRIPTS_LABELS+=("$label")
  TARGET_SCRIPTS_PATHS+=("$dest_scripts")

  for skill_name in "${REQUIRED_SKILLS[@]}"; do
    dest_skill="$dest_base/$skill_name"
    assert_no_symlink_ancestors "$dest_skill" 0
    assert_no_overlap_with_source "$dest_skill" "skill [$skill_name]"
  done

  for idx in "${!SKILL_SRC_FILES[@]}"; do
    src_f="${SKILL_SRC_FILES[$idx]}"
    rel_t="${SKILL_REL_TARGETS[$idx]}"
    dest_f="$dest_base/$rel_t"
    assert_no_symlink_ancestors "$dest_f" 1
    if [ -d "$dest_f" ]; then
      printf 'Error: refusing to overwrite directory with managed file: %s\n' "$dest_f" >&2
      exit 1
    fi
    OP_LABELS+=("$label")
    OP_SOURCES+=("$src_f")
    OP_DESTS+=("$dest_f")
    if [ -e "$dest_f" ]; then
      OP_EXISTS+=(1)
    else
      OP_EXISTS+=(0)
    fi
  done

  for script_name in "${REQUIRED_SCRIPTS[@]}"; do
    src_f="$SCRIPTS_SRC/$script_name"
    dest_f="$dest_scripts/$script_name"
    assert_no_symlink_ancestors "$dest_f" 1
    if [ -d "$dest_f" ]; then
      printf 'Error: refusing to overwrite directory with managed script: %s\n' "$dest_f" >&2
      exit 1
    fi
    OP_LABELS+=("$label")
    OP_SOURCES+=("$src_f")
    OP_DESTS+=("$dest_f")
    if [ -e "$dest_f" ]; then
      OP_EXISTS+=(1)
    else
      OP_EXISTS+=(0)
    fi
  done
done

if [ "$WITH_COMMANDS" -eq 1 ]; then
  assert_no_symlink_ancestors "$COMMANDS_DEST" 0
  COMMANDS_DEST="$(canonicalize_path "$COMMANDS_DEST")"
  assert_no_overlap_with_source "$COMMANDS_DEST" "claude-commands"

  for cmd_name in "${REQUIRED_COMMANDS[@]}"; do
    src_f="$COMMANDS_SRC/$cmd_name"
    dest_f="$COMMANDS_DEST/$cmd_name"
    assert_no_symlink_ancestors "$dest_f" 1
    if [ -d "$dest_f" ]; then
      printf 'Error: refusing to overwrite directory with managed command: %s\n' "$dest_f" >&2
      exit 1
    fi
    OP_LABELS+=("commands")
    OP_SOURCES+=("$src_f")
    OP_DESTS+=("$dest_f")
    if [ -e "$dest_f" ]; then
      OP_EXISTS+=(1)
    else
      OP_EXISTS+=(0)
    fi
  done
fi

# --- Phase 3: Evaluate Skip / Conflict / Copy Plan ---

MODE_LABEL="INSTALL"
if [ "$DRY_RUN" -eq 1 ]; then
  MODE_LABEL="DRY-RUN (no files will be written)"
fi

TARGET_SUMMARY=""
for i in "${!TARGET_LABELS[@]}"; do
  if [ -n "$TARGET_SUMMARY" ]; then
    TARGET_SUMMARY="$TARGET_SUMMARY, "
  fi
  TARGET_SUMMARY="${TARGET_SUMMARY}${TARGET_LABELS[$i]}=${TARGET_PATHS[$i]}"
done

printf '=== OSS Contributor Council Local Installer [%s] ===\n' "$MODE_LABEL"
printf 'Source repo : %s\n' "$REPO_ROOT"
printf 'Targets     : %s\n' "$TARGET_SUMMARY"
printf 'Force       : %s\n' "$([ "$FORCE" -eq 1 ] && printf 'true' || printf 'false')"
printf 'WithCommands: %s\n\n' "$([ "$WITH_COMMANDS" -eq 1 ] && printf 'true' || printf 'false')"

WRITE_INDICES=()
SKIPPED_COUNT=0
CONFLICT_COUNT=0
CURRENT_SECTION=""

for idx in "${!OP_LABELS[@]}"; do
  sec="${OP_LABELS[$idx]}"
  src="${OP_SOURCES[$idx]}"
  dst="${OP_DESTS[$idx]}"
  ex="${OP_EXISTS[$idx]}"

  if [ "$sec" != "$CURRENT_SECTION" ]; then
    if [ -n "$CURRENT_SECTION" ]; then
      printf '\n'
    fi
    CURRENT_SECTION="$sec"
    if [ "$sec" = "commands" ]; then
      printf -- '--- Optional Claude Commands: %s ---\n' "$COMMANDS_DEST"
    else
      for ti in "${!TARGET_LABELS[@]}"; do
        if [ "${TARGET_LABELS[$ti]}" = "$sec" ]; then
          printf -- '--- Target [%s]: %s ---\n' "$sec" "${TARGET_PATHS[$ti]}"
          break
        fi
      done
    fi
  fi

  if [ "$ex" -eq 1 ] && [ "$FORCE" -eq 0 ]; then
    if cmp -s -- "$src" "$dst"; then
      printf '[SKIP]     %s (identical; already up to date)\n' "$dst"
    else
      printf '[CONFLICT] %s (differs from source; re-run with --force to overwrite)\n' "$dst"
      CONFLICT_COUNT=$((CONFLICT_COUNT + 1))
    fi
    SKIPPED_COUNT=$((SKIPPED_COUNT + 1))
    continue
  fi

  if [ "$DRY_RUN" -eq 1 ]; then
    verb="copy"
    if [ "$ex" -eq 1 ]; then
      verb="overwrite"
    fi
    printf '[DRY-RUN]  %s %s -> %s\n' "$verb" "$src" "$dst"
  fi
  WRITE_INDICES+=("$idx")
done

# --- Phase 4: Staged Copy, Byte Verification, and Managed-Files-Only Write ---

INSTALLED_COUNT=0
STAGE_DIR=""
cleanup_stage() {
  if [ -n "${STAGE_DIR:-}" ] && [ -d "$STAGE_DIR" ]; then
    rm -rf -- "$STAGE_DIR"
  fi
}
trap cleanup_stage EXIT

if [ "$DRY_RUN" -eq 0 ] && [ "${#WRITE_INDICES[@]}" -gt 0 ]; then
  STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/oss-council-stage.XXXXXX")"
  STAGED_FILES=()
  seq_num=0
  for idx in "${WRITE_INDICES[@]}"; do
    src="${OP_SOURCES[$idx]}"
    staged="$STAGE_DIR/item-$(printf '%04d' "$seq_num").bin"
    cp -p -- "$src" "$staged"
    if ! cmp -s -- "$src" "$staged"; then
      printf 'Error: staging verification failed (byte mismatch) for %s\n' "$src" >&2
      exit 1
    fi
    STAGED_FILES+=("$staged")
    seq_num=$((seq_num + 1))
  done

  for pos in "${!WRITE_INDICES[@]}"; do
    idx="${WRITE_INDICES[$pos]}"
    src="${OP_SOURCES[$idx]}"
    dst="${OP_DESTS[$idx]}"
    ex="${OP_EXISTS[$idx]}"
    staged="${STAGED_FILES[$pos]}"

    parent="$(dirname -- "$dst")"
    assert_no_symlink_ancestors "$parent" 0
    mkdir -p -- "$parent"
    assert_no_symlink_ancestors "$dst" 1
    cp -p -- "$staged" "$dst"

    if [ "$ex" -eq 1 ]; then
      printf '[OVERWRITE] %s -> %s\n' "$src" "$dst"
    else
      printf '[COPY]     %s -> %s\n' "$src" "$dst"
    fi
    INSTALLED_COUNT=$((INSTALLED_COUNT + 1))
  done
fi

printf '\n'
if [ "$WITH_COMMANDS" -eq 0 ] && [ "${#AVAILABLE_COMMANDS[@]}" -gt 0 ]; then
  printf '[INFO] Optional Claude Code slash commands available (%d files in .claude/commands/oss-*.md).\n' "${#AVAILABLE_COMMANDS[@]}"
  printf '       Re-run with --with-commands to copy them into %s\n\n' "$COMMANDS_DEST"
fi

if [ "$DRY_RUN" -eq 1 ]; then
  printf 'Trusted scripts path ($TOOLS) [planned]:\n'
else
  printf 'Trusted scripts path ($TOOLS):\n'
fi
for ti in "${!TARGET_SCRIPTS_LABELS[@]}"; do
  printf '  [%s] %s\n' "${TARGET_SCRIPTS_LABELS[$ti]}" "${TARGET_SCRIPTS_PATHS[$ti]}"
done
printf '\n'

if [ "$DRY_RUN" -eq 1 ]; then
  printf 'Dry-run complete: %d file operation(s) planned, %d skipped (%d conflict(s)). Zero files modified.\n' \
    "${#WRITE_INDICES[@]}" "$SKIPPED_COUNT" "$CONFLICT_COUNT"
else
  printf 'Install complete: %d file(s) installed, %d skipped (%d conflict(s)). Unrelated user files preserved; no system configs or hooks modified.\n' \
    "$INSTALLED_COUNT" "$SKIPPED_COUNT" "$CONFLICT_COUNT"
fi
