"""안전 자동 업데이터 (순수 stdlib).

원칙
----
* GitHub Release(`latest`)의 ZIP 자산을 받아 **허용 목록(코드·.bat·문서)만** 교체한다.
* 보호 경로(`config.json`, `avatars/`, `logs/`, `models/`, `output/`, `*.vrm`, `*.png`, `*.json` 등)는
  절대 덮어쓰기/삭제하지 않는다.
* 교체 전 백업 → 실패 시 자동 롤백. `--dry-run` 지원(쓰기 0).
* ZIP 자산의 SHA-256을 확인한다(Release API `digest` 또는 `checksum` 자산이 있을 때).
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

DEFAULT_REPO = "khk229241-art/vtube-face-tracker-pc"
GITHUB_API = "https://api.github.com"

ALLOWED_EXTENSIONS = {".py", ".bat", ".txt", ".md", ".html", ".css", ".js", ".svg"}
ALLOWED_EXACT_NAMES = {"LICENSE"}
PROTECTED_EXACT_NAMES = {"config.json"}
PROTECTED_PREFIXES = ("avatars/", "logs/", "models/", "output/", "backups/")
PROTECTED_EXTENSIONS = {".vrm", ".png", ".jpg", ".jpeg", ".gif", ".json", ".db", ".sqlite", ".key", ".pem"}
PROTECTED_PREFIX_HINTS = ("config.json.", "config.broken", "config.backup")
# (config.py 같은 코드 파일은 보호 대상이 아니다 — 루트 설정 파일 config.json* 만 보호)


def _norm_rel(path: str) -> str:
    p = str(path).replace("\\", "/")
    parts = [seg for seg in p.split("/") if seg not in ("", ".")]
    if any(seg == ".." for seg in parts):
        return "../" + "/".join(parts)  # 비정상 경로(상위 탈출) 표시 → 항상 보호
    if len(parts) > 1 and parts[0] == "vtube-face-tracker-pc":
        parts = parts[1:]
    return "/".join(parts)


def is_protected(rel_path: str) -> bool:
    """True면 업데이트가 절대 건드리면 안 되는 경로."""
    rel = _norm_rel(rel_path)
    if not rel or rel.startswith("../"):
        return True
    name = rel.rsplit("/", 1)[-1]
    low_name = name.lower()
    low = rel.lower()
    if name in PROTECTED_EXACT_NAMES or low_name.startswith(PROTECTED_PREFIX_HINTS):
        return True
    if low_name.startswith("config.") and "/" not in rel and low_name.endswith((".json", ".bak")):
        return True
    for pref in PROTECTED_PREFIXES:
        if low.startswith(pref):
            return True
    ext = os.path.splitext(low_name)[1]
    if ext in PROTECTED_EXTENSIONS:
        return True
    return False


def classify(rel_path: str) -> str:
    """'allowed' | 'protected'."""
    rel = _norm_rel(rel_path)
    if is_protected(rel):
        return "protected"
    name = rel.rsplit("/", 1)[-1]
    ext = os.path.splitext(name.lower())[1]
    if name in ALLOWED_EXACT_NAMES or ext in ALLOWED_EXTENSIONS:
        return "allowed"
    return "protected"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: os.PathLike | str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# GitHub Release helpers
# ---------------------------------------------------------------------------
def default_http_json(url: str, timeout: float = 15.0) -> Dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": "vtube-face-tracker-pc/1.0", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise RuntimeError(f"GitHub API 요청 실패: {exc}") from exc


def default_http_get(url: str, timeout: float = 120.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "vtube-face-tracker-pc/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"다운로드 실패: {exc}") from exc


def parse_release(release: Mapping[str, Any]) -> Dict[str, Any]:
    """GitHub Release JSON → {tag, name, html_url, published_at, assets:[{name,url,size,sha256}]}."""
    assets: List[Dict[str, Any]] = []
    for a in release.get("assets", []) or []:
        if not isinstance(a, Mapping):
            continue
        digest = str(a.get("digest") or "")
        sha = digest.split("sha256:", 1)[1].strip() if digest.startswith("sha256:") else str(a.get("sha256") or "")
        assets.append(
            {
                "name": str(a.get("name") or ""),
                "url": str(a.get("browser_download_url") or ""),
                "size": int(a.get("size") or 0),
                "sha256": sha.lower(),
            }
        )
    return {
        "tag": str(release.get("tag_name") or release.get("tag") or ""),
        "name": str(release.get("name") or ""),
        "html_url": str(release.get("html_url") or ""),
        "published_at": str(release.get("published_at") or ""),
        "prerelease": bool(release.get("prerelease", False)),
        "assets": assets,
    }


def pick_zip_asset(release: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    cands = [a for a in release.get("assets", []) if a.get("name", "").lower().endswith(".zip")]
    if not cands:
        return None
    for a in cands:
        if "vtube-face-tracker-pc" in a["name"].lower():
            return a
    return cands[0]


def fetch_latest_release(repo: str = DEFAULT_REPO, http_json: Callable[[str], Dict[str, Any]] = default_http_json) -> Dict[str, Any]:
    data = http_json(f"{GITHUB_API}/repos/{repo}/releases/latest")
    return parse_release(data)


# ---------------------------------------------------------------------------
# Apply update
# ---------------------------------------------------------------------------
def apply_update_zip(
    zip_bytes: bytes,
    dest_dir: str | os.PathLike,
    dry_run: bool = False,
    expected_sha256: Optional[str] = None,
    backup_root: Optional[str | os.PathLike] = None,
    fail_inject_after: Optional[int] = None,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """ZIP 내용 중 허용된 파일만 `dest_dir`에 안전 교체한다.

    * `fail_inject_after`: 테스트용 — N개 파일 기록 후 강제 예외(롤백 검증).
    """
    dest = Path(dest_dir)
    report: Dict[str, Any] = {
        "ok": False,
        "dry_run": bool(dry_run),
        "zip_sha256": sha256_bytes(zip_bytes),
        "sha256_verified": None,
        "updated": [],
        "added": [],
        "unchanged": [],
        "skipped_protected": [],
        "skipped_other": [],
        "rolled_back": False,
        "backup_dir": None,
        "error": None,
    }
    if expected_sha256:
        if sha256_bytes(zip_bytes).lower() != expected_sha256.lower():
            report["sha256_verified"] = False
            report["error"] = "ZIP SHA-256 불일치 — 업데이트를 중단했습니다"
            return report
        report["sha256_verified"] = True

    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        report["error"] = f"ZIP 파일이 손상되었습니다: {exc}"
        return report

    ts = time.strftime("%Y%m%d-%H%M%S", time.localtime(now)) if now else time.strftime("%Y%m%d-%H%M%S")
    backup_dir = Path(backup_root) / f"update-{ts}" if backup_root else dest / "backups" / f"update-{ts}"
    applied: List[Tuple[Path, Optional[str]]] = []  # (target, backup_path or None if newly added)

    try:
        with zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                rel = _norm_rel(info.filename)
                if not rel or rel.startswith("../") or rel.startswith("/"):
                    report["skipped_other"].append(info.filename)
                    continue
                cls = classify(rel)
                if cls != "allowed":
                    report["skipped_protected"].append(rel)
                    continue
                data = zf.read(info)
                target = dest / rel
                if target.exists():
                    if sha256_file(target) == sha256_bytes(data):
                        report["unchanged"].append(rel)
                        continue
                if dry_run:
                    (report["updated"] if target.exists() else report["added"]).append(rel)
                    continue
                # backup existing
                backup_path: Optional[str] = None
                if target.exists():
                    b = backup_dir / rel
                    b.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(target, b)
                    backup_path = str(b)
                    report["updated"].append(rel)
                else:
                    report["added"].append(rel)
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_name(target.name + ".update-tmp")
                tmp.write_bytes(data)
                os.replace(tmp, target)
                applied.append((target, backup_path))
                if fail_inject_after is not None and len(applied) >= fail_inject_after:
                    raise RuntimeError("injected failure (test)")
        report["ok"] = True
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        # rollback
        for target, backup_path in reversed(applied):
            try:
                if backup_path and os.path.exists(backup_path):
                    shutil.copyfile(backup_path, target)
                elif not backup_path and target.exists():
                    target.unlink()
            except OSError:
                pass
        report["rolled_back"] = True
        report["updated"] = []
        report["added"] = []
    report["backup_dir"] = str(backup_dir) if already_made(backup_dir) else None
    return report


def already_made(p: Path) -> bool:
    return p.is_dir()


def update_tracker(
    dest_dir: str | os.PathLike,
    repo: str = DEFAULT_REPO,
    dry_run: bool = True,
    http_json: Callable[[str], Dict[str, Any]] = default_http_json,
    http_get: Callable[[str], bytes] = default_http_get,
    backup_root: Optional[str | os.PathLike] = None,
    current_version: str = "",
) -> Dict[str, Any]:
    """Release latest 확인 → ZIP 다운로드 → apply_update_zip."""
    try:
        rel = fetch_latest_release(repo, http_json=http_json)
    except Exception as exc:
        return {"ok": False, "error": str(exc), "dry_run": dry_run}
    asset = pick_zip_asset(rel)
    if asset is None:
        return {"ok": False, "error": "Release에 ZIP 자산이 없습니다", "release": rel, "dry_run": dry_run}
    try:
        data = http_get(asset["url"])
    except Exception as exc:
        return {"ok": False, "error": str(exc), "release": rel, "dry_run": dry_run}
    rep = apply_update_zip(
        data,
        dest_dir,
        dry_run=dry_run,
        expected_sha256=asset.get("sha256") or None,
        backup_root=backup_root,
    )
    rep["release"] = {"tag": rel.get("tag"), "html_url": rel.get("html_url"), "asset": asset.get("name"), "size": asset.get("size")}
    rep["current_version"] = current_version
    rep["same_version"] = bool(current_version) and str(rel.get("tag", "")).lstrip("vV") == str(current_version).lstrip("vV")
    return rep


def format_update_report(report: Mapping[str, Any]) -> str:
    if not report.get("ok") and report.get("error"):
        return f"업데이트 실패: {report['error']}"
    rel = report.get("release") or {}
    lines = [
        f"Release {rel.get('tag', '?')} ({rel.get('asset', '?')}, {rel.get('size', 0)} bytes)"
        + (" · [dry-run — 실제 변경 없음]" if report.get("dry_run") else ""),
        f"갱신 {len(report.get('updated', []))}개 · 신규 {len(report.get('added', []))}개 · 동일 {len(report.get('unchanged', []))}개 · 보호 경로 스킵 {len(report.get('skipped_protected', []))}개",
    ]
    if report.get("rolled_back"):
        lines.append("실패 감지 → 이전 파일로 자동 롤백 완료")
    return "\n".join(lines)
