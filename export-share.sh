#!/usr/bin/env bash
# Build a clean, shareable zip of ONLY TAC 376/capstone/slice-b/ (zero tmp/, .3dm, secrets, or 302A files).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
OUT_ZIP="${1:-$ROOT/first-occupant-slice-b-share.zip}"
case "$OUT_ZIP" in
  *.zip) ;;
  *) echo "Refusing non-.zip output path: $OUT_ZIP" >&2; exit 2 ;;
esac
rm -f "$OUT_ZIP"

python3 - "$ROOT" "$OUT_ZIP" <<'PY'
import json, re, subprocess, sys, zipfile
from pathlib import Path

root = Path(sys.argv[1]).resolve()
out_zip = Path(sys.argv[2]).resolve()
exclude_dirs = {"tmp", "__pycache__", ".pytest_cache", ".DS_Store", ".git"}
exclude_exts = {".pyc", ".zip", ".3dm", ".3dmbak", ".lock"}
text_exts = {".md", ".txt", ".py", ".sh", ".json", ".jsonl", ".html", ".svg", ".patch", ".csv", ".yml", ".yaml", ".gitignore", ""}

# Prefer git-tracked files so untracked local scratch (e.g. store/*__workbench.json) never leaks into the share zip.
git_probe = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "."], capture_output=True, check=False)
if git_probe.returncode == 0 and git_probe.stdout:
    candidates = [root / rel for rel in git_probe.stdout.decode("utf-8").split("\0") if rel]
    source_mode = "git-tracked"
else:
    candidates = sorted(root.rglob("*"))
    source_mode = "filesystem-filtered"

home_str = str(Path.home())
worktree_re = re.compile(re.escape(home_str) + r"/projects/_worktrees/TAC 376/[^/\"'\s]+")
home_re = re.compile(re.escape(home_str))

def _scrub_text(raw: str) -> str:
    s = worktree_re.sub("<REPO_ROOT>", raw)
    return home_re.sub("<HOME>", s)

count = 0
scrubbed_files = 0
with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for p in sorted(candidates):
        if p.is_symlink() or not p.is_file():
            continue
        rel = p.relative_to(root)
        if any(part in exclude_dirs or part.startswith(".env") for part in rel.parts):
            continue
        if p.suffix.lower() in exclude_exts or p.name == ".DS_Store" or p.name.endswith("__workbench.json"):
            continue
        if p.resolve() == out_zip:
            continue
        arcname = str(Path("first-occupant-slice-b") / rel)
        if p.suffix.lower() in text_exts:
            raw_bytes = p.read_bytes()
            try:
                txt = raw_bytes.decode("utf-8")
                clean = _scrub_text(txt)
                if clean != txt:
                    if p.suffix.lower() == ".json":
                        json.loads(clean)
                    scrubbed_files += 1
                    zi = zipfile.ZipInfo.from_file(p, arcname); zi.compress_type = zipfile.ZIP_DEFLATED
                    zf.writestr(zi, clean.encode("utf-8"))
                else:
                    zf.write(p, arcname=arcname)
            except UnicodeDecodeError:
                zf.write(p, arcname=arcname)
        else:
            zf.write(p, arcname=arcname)
        count += 1

# Post-build self-audit of the finished archive (names + personal path & secret scan)
secret_re = re.compile(rb"(?:sk-[A-Za-z0-9_-]{20,}|lin_api_[A-Za-z0-9]+|ghp_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|BEGIN (?:RSA|OPENSSH|EC) PRIVATE KEY)")
with zipfile.ZipFile(out_zip) as zf:
    for info in zf.infolist():
        nm = info.filename
        if any(nm.lower().endswith(ext) for ext in exclude_exts) or "/tmp/" in nm or "__pycache__" in nm or "__workbench.json" in nm:
            raise SystemExit(f"EXPORT AUDIT FAILED (bad member): {nm}")
        data = zf.read(nm)
        if Path(nm).suffix.lower() in text_exts:
            if home_str.encode("utf-8") in data:
                raise SystemExit(f"EXPORT AUDIT FAILED (personal path leaked): {nm}")
            if secret_re.search(data):
                raise SystemExit(f"EXPORT AUDIT FAILED (secret pattern hit): {nm}")

print(f"Created {out_zip} ({count} files, {out_zip.stat().st_size / (1024*1024):.2f} MB, mode={source_mode}, scrubbed={scrubbed_files}, audit=PASS)")
PY
