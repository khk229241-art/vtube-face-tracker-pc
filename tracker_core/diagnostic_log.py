"""진단 로그 내보내기 — 비밀값 자동 마스킹(`[REDACTED]`).

* API 키(`sk-...`), `Bearer ...`, `api_key=...`, `token=...`, 이메일 등을 기록 전에
  가린다.
* 설정 dict에서 키 이름에 token/secret/password/api_key 가 들어가면 값 전체를 가린다.
"""

from __future__ import annotations

import os
import platform
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

REDACTED = "[REDACTED]"

# (pattern, replacement) — 순서 중요
_PATTERNS = [
    (re.compile(r"sk-[A-Za-z0-9_\-]{10,}"), REDACTED),
    (re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._\-]{8,}"), r"\1 " + REDACTED),
    (re.compile(r"(?i)(api[_-]?key\s*[=:]\s*['\"]?)([^\s'\",;&]+)"), r"\1" + REDACTED),
    (re.compile(r"(?i)(authenticationtoken\"?\s*[:=]\s*\"?)([A-Za-z0-9\-_\.]{6,})"), r"\1" + REDACTED),
    (re.compile(r"(?i)(\b[\w\-]*token\b\s*[=:]\s*['\"]?)([^\s'\",;&]{4,})"), r"\1" + REDACTED),
    (re.compile(r"(?i)(password\s*[=:]\s*['\"]?)([^\s'\",;&]+)"), r"\1" + REDACTED),
    (re.compile(r"(?i)(secret\s*[=:]\s*['\"]?)([^\s'\",;&]+)"), r"\1" + REDACTED),
    (re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
]
_SECRET_KEY_HINTS = ("token", "secret", "password", "api_key", "apikey", "authorization", "auth_key", "private_key")


def mask_secrets(text: str) -> str:
    """문자열에서 비밀값 패턴을 `[REDACTED]`로 치환한다."""
    if not isinstance(text, str):
        text = str(text)
    out = text
    for pat, repl in _PATTERNS:
        out = pat.sub(repl, out)
    return out


def _is_secret_key(key: str) -> bool:
    k = str(key).lower()
    return any(h in k for h in _SECRET_KEY_HINTS)


def mask_settings_dict(obj: Any) -> Any:
    """설정 dict/list 재귀 마스킹: 키 이름이 비밀값이면 값 전체를 가린다."""
    if isinstance(obj, Mapping):
        out: Dict[str, Any] = {}
        for k, v in obj.items():
            if _is_secret_key(str(k)):
                out[str(k)] = REDACTED if v not in ("", None) else ""
            else:
                out[str(k)] = mask_settings_dict(v)
        return out
    if isinstance(obj, (list, tuple)):
        return [mask_settings_dict(v) for v in obj]
    if isinstance(obj, str):
        return mask_secrets(obj)
    return obj


def collect_diagnostics(
    settings: Optional[Any] = None,
    app_version: str = "1.0.0",
    base_dir: Optional[str | Path] = None,
    extra_lines: Optional[Iterable[str]] = None,
) -> str:
    """마스킹된 진단 텍스트 생성 (파일 쓰기 없음 — 순수 함수)."""
    lines: List[str] = []
    lines.append("=== vtube-face-tracker-pc 진단 로그 ===")
    lines.append(f"생성 시각: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"앱 버전: {app_version}")
    lines.append(f"Python: {sys.version.split()[0]} ({platform.python_implementation()})")
    lines.append(f"OS: {platform.platform()} / {platform.system()} {platform.release()}")
    lines.append(f"실행 위치: {base_dir if base_dir is not None else os.getcwd()}")
    lines.append("")

    # optional packages
    lines.append("[패키지]")
    for mod in ("cv2", "mediapipe", "numpy", "websockets", "ai_edge_litert", "tflite_runtime", "PIL"):
        try:
            spec_found = True
            __import__(mod) if mod in ("cv2", "numpy") else None
            ver = ""
            if spec_found:
                m = sys.modules.get(mod)
                ver = getattr(m, "__version__", "") if m is not None else ""
            lines.append(f"  {mod}: 설치됨 {ver}".rstrip())
        except Exception:
            try:
                import importlib.util

                ok = importlib.util.find_spec(mod) is not None
            except Exception:
                ok = False
            lines.append(f"  {mod}: {'설치됨' if ok else '없음'}")
    lines.append("")

    if settings is not None:
        try:
            data = settings.to_dict() if hasattr(settings, "to_dict") else dict(settings)
        except Exception:
            data = {"error": "settings 직렬화 실패"}
        masked = mask_settings_dict(data)
        lines.append("[설정(비밀값 마스킹됨)]")
        try:
            import json

            lines.append(json.dumps(masked, ensure_ascii=False, indent=2, default=str))
        except Exception:
            lines.append(str(masked))
        lines.append("")

    if extra_lines:
        lines.append("[추가 정보]")
        for ln in extra_lines:
            lines.append(mask_secrets(str(ln)))
        lines.append("")

    text = "\n".join(lines)
    return mask_secrets(text)


def write_diagnostic_log(
    out_dir: str | Path,
    settings: Optional[Any] = None,
    app_version: str = "1.0.0",
    base_dir: Optional[str | Path] = None,
    extra_lines: Optional[Iterable[str]] = None,
) -> str:
    """`out_dir/diagnostic-YYYYmmdd-HHMMSS.log` 생성 후 경로 반환."""
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)
    name = f"diagnostic-{time.strftime('%Y%m%d-%H%M%S')}.log"
    p = d / name
    p.write_text(
        collect_diagnostics(settings=settings, app_version=app_version, base_dir=base_dir, extra_lines=extra_lines),
        encoding="utf-8",
    )
    return str(p)
