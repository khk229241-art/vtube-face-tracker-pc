"""수동 자동 복구 점검 (`self_heal`) — **사용자가 버튼을 눌렀을 때만** 실행된다.

절대 앱 시작 시 자동으로 파일을 고치지 않는다. `run_checks()`는 읽기 전용 진단,
`apply_fixes()`는 명시적 호출 시에만 복구를 수행한다.

점검·복구 대상
--------------
1. 손상된 `config.json` → 백업 후 기본값 복구
2. 누락된 폴더(`logs/`, `avatars/`, `output/`) 생성
3. 기본 포트 충돌(39539 VMC / 9000 VRChat / 39540 3D 브리지) 확인 + 대체 포트 제안
4. 모델 파일(`models/face_landmarker.task`) 누락 안내(자동 다운로드 안 함)
5. 필수 패키지(cv2, numpy, mediapipe) 설치 여부
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import socket
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from .config import TrackerSettings, load_config, save_config

DEFAULT_PORTS: Dict[str, int] = {"vmc": 39539, "vrchat": 9000, "ws_bridge": 39540}
REQUIRED_DIRS = ("logs", "avatars", "output")
REQUIRED_PACKAGES = ("numpy", "cv2", "mediapipe")


@dataclass
class HealCheck:
    id: str
    label: str
    status: str  # ok | warn | error
    detail: str = ""
    fixable: bool = False
    fix_hint: str = ""


def _port_free(port: int, host: str = "127.0.0.1") -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((host, int(port)))
        return True
    except OSError:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


def suggest_port(port: int, attempts: int = 20, port_checker=None) -> Optional[int]:
    """충돌한 포트 대신 쓸 수 있는 다음 빈 포트 제안."""
    checker = port_checker or _port_free
    for p in range(int(port) + 1, int(port) + 1 + attempts):
        if p <= 65535 and checker(p):
            return p
    return None


def run_checks(
    base_dir: str | os.PathLike,
    settings_path: Optional[str | os.PathLike] = None,
    port_checker=_port_free,
    package_checker=None,
) -> List[HealCheck]:
    """읽기 전용 점검."""
    base = Path(base_dir)
    cfg_path = Path(settings_path) if settings_path else base / "config.json"
    checks: List[HealCheck] = []

    # 1) config.json
    if not cfg_path.exists():
        checks.append(HealCheck("config", "config.json", "warn", "설정 파일이 아직 없습니다(첫 실행 시 자동 생성).", fixable=True, fix_hint="기본 설정 생성"))
    else:
        broken = False
        err = ""
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
            if not isinstance(data, dict):
                broken = True
                err = "최상위가 객체가 아닙니다"
        except Exception as exc:  # noqa: BLE001
            broken = True
            err = f"{type(exc).__name__}: {exc}"
        if broken:
            checks.append(HealCheck("config", "config.json", "error", f"JSON이 손상되었습니다 — {err}", fixable=True, fix_hint="손상 파일을 백업하고 기본값으로 복구"))
        else:
            checks.append(HealCheck("config", "config.json", "ok", "정상"))

    # 2) folders
    for d in REQUIRED_DIRS:
        p = base / d
        if p.is_dir():
            checks.append(HealCheck(f"dir:{d}", f"{d}/ 폴더", "ok", "있음"))
        else:
            checks.append(HealCheck(f"dir:{d}", f"{d}/ 폴더", "warn", "없음", fixable=True, fix_hint="폴더 생성"))

    # 3) ports
    for name, port in DEFAULT_PORTS.items():
        try:
            free = bool(port_checker(port))
        except Exception:
            free = True
        if free:
            checks.append(HealCheck(f"port:{name}", f"포트 {port} ({name})", "ok", "사용 가능"))
        else:
            alt = suggest_port(port, port_checker=port_checker)
            hint = f"다른 프로그램이 사용 중 — 대체 포트 제안: {alt}" if alt else "다른 프로그램이 사용 중 — 대체 포트를 찾지 못했습니다(설정에서 직접 변경)"
            checks.append(HealCheck(f"port:{name}", f"포트 {port} ({name})", "warn", hint, fixable=False, fix_hint=hint))

    # 4) model file
    model = base / "models" / "face_landmarker.task"
    if model.is_file() and model.stat().st_size > 10000:
        checks.append(HealCheck("model", "MediaPipe 모델", "ok", f"있음 ({model.stat().st_size} bytes)"))
    else:
        checks.append(HealCheck("model", "MediaPipe 모델", "warn", "models/face_landmarker.task 없음 — download_models.bat을 실행하세요", fixable=False, fix_hint="download_models.bat 실행"))

    # 5) packages
    checker = package_checker or (lambda name: importlib.util.find_spec(name) is not None)
    for pkg in REQUIRED_PACKAGES:
        try:
            ok = bool(checker(pkg))
        except Exception:
            ok = False
        if ok:
            checks.append(HealCheck(f"pkg:{pkg}", f"패키지 {pkg}", "ok", "설치됨"))
        else:
            checks.append(HealCheck(f"pkg:{pkg}", f"패키지 {pkg}", "warn", "미설치 — run_tracker.bat을 다시 실행하세요", fixable=False, fix_hint="pip install -r requirements.txt"))
    return checks


def apply_fixes(
    base_dir: str | os.PathLike,
    settings_path: Optional[str | os.PathLike] = None,
    checks: Optional[List[HealCheck]] = None,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """사용자가 버튼을 눌렀을 때만 호출: 안전한 복구만 수행."""
    base = Path(base_dir)
    cfg_path = Path(settings_path) if settings_path else base / "config.json"
    checks = checks if checks is not None else run_checks(base, cfg_path)
    actions: List[str] = []
    report: Dict[str, Any] = {"ok": True, "actions": actions, "suggested_ports": {}, "warnings": []}
    for c in checks:
        if c.id == "config" and c.fixable:
            if c.status == "error":
                ts = time.strftime("%Y%m%d-%H%M%S", time.localtime(now)) if now else time.strftime("%Y%m%d-%H%M%S")
                backup = cfg_path.with_name(f"config.json.broken-{ts}")
                try:
                    shutil.copyfile(cfg_path, backup)
                    actions.append(f"손상된 config.json 백업 → {backup.name}")
                except OSError:
                    actions.append("config.json 백업 실패(계속 진행)")
                try:
                    settings, _ = load_config(cfg_path)
                    save_config(cfg_path, settings)
                    actions.append("config.json 기본값으로 복구")
                except OSError as exc:
                    report["ok"] = False
                    report["warnings"].append(f"config.json 복구 실패: {exc}")
            elif c.status == "warn" and not cfg_path.exists():
                try:
                    save_config(cfg_path, TrackerSettings())
                    actions.append("기본 config.json 생성")
                except OSError as exc:
                    report["ok"] = False
                    report["warnings"].append(f"config.json 생성 실패: {exc}")
        elif c.id.startswith("dir:") and c.fixable:
            dname = c.id.split(":", 1)[1]
            try:
                (base / dname).mkdir(parents=True, exist_ok=True)
                actions.append(f"{dname}/ 폴더 생성")
            except OSError as exc:
                report["ok"] = False
                report["warnings"].append(f"{dname}/ 생성 실패: {exc}")
        elif c.id.startswith("port:") and c.status != "ok":
            name = c.id.split(":", 1)[1]
            report["suggested_ports"][name] = c.detail
    report["checks"] = [asdict(c) for c in checks]
    return report


def format_checks(checks: List[HealCheck]) -> str:
    icon = {"ok": "✓", "warn": "▲", "error": "✕"}
    lines = []
    for c in checks:
        lines.append(f"{icon.get(c.status, '?')} {c.label}: {c.detail}")
    return "\n".join(lines)


def format_fix_report(report: Mapping[str, Any]) -> str:
    actions = report.get("actions") or []
    lines = ["자동 복구 완료:" if report.get("ok") else "자동 복구 중 일부 실패:"]
    if actions:
        lines += [f"  · {a}" for a in actions]
    else:
        lines.append("  · 수행할 복구가 없었습니다(이미 정상)")
    for w in report.get("warnings") or []:
        lines.append(f"  ! {w}")
    sp = report.get("suggested_ports") or {}
    for name, detail in sp.items():
        lines.append(f"  · {name}: {detail}")
    return "\n".join(lines)
