"""JSON 설정 로드/저장 + 프리셋 적용/사용자 조정 판별.

* 모든 항목은 개별 저장된다(프리셋은 추천 초기값일 뿐, 강제 잠금 없음).
* 깨진 JSON은 `config.json.broken-<시각>`으로 백업하고 기본값으로 자동 복구한다.
"""

from __future__ import annotations

import dataclasses
import json
import os
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple, Union

from . import performance as perf
from .pose_math import is_finite_number

CONFIG_VERSION = 1


def _as_bool(v: Any, default: bool) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("1", "true", "yes", "on", "y"):
            return True
        if s in ("0", "false", "no", "off", "n"):
            return False
    return default


def _as_int(v: Any, default: int, lo: Optional[int] = None, hi: Optional[int] = None) -> int:
    try:
        if isinstance(v, bool):
            raise ValueError
        n = int(round(float(v)))
    except (TypeError, ValueError):
        return default
    if lo is not None:
        n = max(lo, n)
    if hi is not None:
        n = min(hi, n)
    return n


def _as_float(v: Any, default: float, lo: Optional[float] = None, hi: Optional[float] = None) -> float:
    if not is_finite_number(v):
        return default
    f = float(v)
    if lo is not None:
        f = max(lo, f)
    if hi is not None:
        f = min(hi, f)
    return f


def _as_str(v: Any, default: str) -> str:
    return str(v) if isinstance(v, (str, int, float)) else default


@dataclass
class TrackerSettings:
    # --- general --------------------------------------------------------
    config_version: int = CONFIG_VERSION
    preset: str = "standard"
    engine: str = "mediapipe"  # mediapipe | gnm | mock
    camera_index: int = 0
    mirror_preview: bool = True

    # --- capture / quality (preset-controlled recommended values) -------
    width: int = 480
    height: int = 360
    fps: int = 30
    blendshape_tier: int = 24  # 12 | 24 | 52 | 68(52 + OpenXR 68)
    enable_preview: bool = True
    delta_threshold: float = 0.012
    smoothing_min_cutoff: float = 1.5
    smoothing_beta: float = 0.07

    # --- feature toggles ------------------------------------------------
    enable_head_pose: bool = True
    enable_eye_tracking: bool = True
    enable_mouth_expression: bool = True
    enable_micro_expressions: bool = True
    enable_interpolation: bool = True
    output_hz: float = 60.0  # 30 | 60
    auto_quality_scale: bool = False  # 기본 OFF — 사용자가 켰을 때만 자동 하향

    # --- tuning sliders -------------------------------------------------
    expression_sensitivity: float = 1.0   # 0.2 ~ 2.5
    deadzone: float = 0.03                 # 0.0 ~ 0.3
    head_sensitivity: float = 1.0
    head_deadzone_deg: float = 0.0
    max_extrapolate_ms: float = 120.0      # 0 ~ 400
    neutral_after_ms: float = 500.0        # 100 ~ 3000
    neutral_blend_ms: float = 350.0        # 50 ~ 2000
    interp_smoothing_ms: float = 40.0      # 5 ~ 200

    # --- outputs --------------------------------------------------------
    vmc_enabled: bool = True
    vmc_host: str = "127.0.0.1"
    vmc_port: int = 39539
    vmc_blendshape_set: str = "arkit"  # arkit | openxr
    heartbeat_s: float = 1.0

    vrchat_enabled: bool = False
    vrchat_host: str = "127.0.0.1"
    vrchat_port: int = 9000
    vrchat_prefix: str = "/avatar/parameters/"
    vrchat_send_face_tracking: bool = True
    vrchat_head_range_deg: float = 60.0

    json_udp_enabled: bool = False
    json_udp_host: str = "127.0.0.1"
    json_udp_port: int = 39540

    vts_enabled: bool = False
    vts_url: str = "ws://127.0.0.1:8001"
    vts_plugin_name: str = "VTube Face Tracker PC"
    vts_plugin_developer: str = "vtube-face-tracker-pc"
    vts_token: str = ""

    # --- emotion / avatar studio / stages ------------------------------
    enable_emotion_engine: bool = True
    avatar_studio: Dict[str, Any] = field(default_factory=dict)
    stage3d_quality: str = "standard"  # standard | high (그림자·안티앨리어싱·2x 픽셀비율)
    gpu_delegate: str = "cpu"  # cpu | cuda | directml (안내용 — MediaPipe Python 기본 CPU)
    gnm_model_variant: str = "edge_xxs"  # edge_xxs | vit_large (비실시간 안내 슬롯)
    ws_bridge_enabled: bool = True
    ws_bridge_host: str = "127.0.0.1"
    ws_bridge_port: int = 39540
    stage_bounce: bool = True
    stage_background: str = "chroma_green"  # chroma_green | chroma_blue | dark

    # --- engine paths / misc -------------------------------------------
    mediapipe_model_path: str = "models/face_landmarker.task"
    gnm_model_path: str = "models/gnm/v4_0/tflite/glr_head_small/model.tflite"
    gnm_metadata_path: str = "models/gnm/v4_0/tflite/glr_head_small/metadata.json"
    head_sign_yaw: float = 1.0
    head_sign_pitch: float = 1.0
    head_sign_roll: float = 1.0
    calibration: Dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------
    def apply_preset(self, key: str) -> None:
        """Apply a preset's recommended values (one-shot; anything can then be overridden)."""
        k = perf.normalize_preset_key(key)
        self.preset = k
        for fname, value in perf.preset_values(k).items():
            setattr(self, fname, value)

    @property
    def is_custom(self) -> bool:
        return perf.is_custom_settings(self)

    @property
    def badge_text(self) -> str:
        return perf.badge_text(self)

    @property
    def preset_label(self) -> str:
        return perf.get_preset(self.preset).label

    def features(self) -> Dict[str, bool]:
        return {
            "enable_head_pose": self.enable_head_pose,
            "enable_eye_tracking": self.enable_eye_tracking,
            "enable_mouth_expression": self.enable_mouth_expression,
            "enable_micro_expressions": self.enable_micro_expressions,
            "enable_preview": self.enable_preview,
        }

    def active_arkit(self) -> Tuple[str, ...]:
        return perf.active_arkit_names(self.blendshape_tier, self.features())

    def active_openxr(self) -> Tuple[str, ...]:
        return perf.active_openxr_names(self.features())

    @property
    def emit_openxr(self) -> bool:
        return int(self.blendshape_tier) == 68

    @property
    def frame_budget_ms(self) -> float:
        return 1000.0 / max(1, int(self.fps))

    # ------------------------------------------------------------------
    def normalize(self) -> List[str]:
        """Clamp/repair fields in place. Returns a list of warning strings."""
        warnings: List[str] = []
        self.preset = perf.normalize_preset_key(self.preset)
        if self.engine not in ("mediapipe", "gnm", "mock"):
            warnings.append(f"알 수 없는 엔진 '{self.engine}' → mediapipe 사용")
            self.engine = "mediapipe"
        self.camera_index = _as_int(self.camera_index, 0, 0, 16)
        if int(self.blendshape_tier) not in perf.TIERS:
            warnings.append(f"blendshape_tier {self.blendshape_tier} → 52로 보정")
            self.blendshape_tier = 52
        self.blendshape_tier = int(self.blendshape_tier)
        self.width = _as_int(self.width, 480, 160, 3840)
        self.height = _as_int(self.height, 360, 120, 2160)
        self.fps = _as_int(self.fps, 30, 5, 60)
        self.output_hz = float(_as_int(self.output_hz, 60, 15, 120))
        self.delta_threshold = _as_float(self.delta_threshold, 0.012, 0.0, 1.0)
        self.smoothing_min_cutoff = _as_float(self.smoothing_min_cutoff, 1.5, 0.1, 10.0)
        self.smoothing_beta = _as_float(self.smoothing_beta, 0.07, 0.0, 2.0)
        self.expression_sensitivity = _as_float(self.expression_sensitivity, 1.0, 0.1, 3.0)
        self.deadzone = _as_float(self.deadzone, 0.03, 0.0, 0.6)
        self.head_sensitivity = _as_float(self.head_sensitivity, 1.0, 0.1, 3.0)
        self.head_deadzone_deg = _as_float(self.head_deadzone_deg, 0.0, 0.0, 15.0)
        self.max_extrapolate_ms = _as_float(self.max_extrapolate_ms, 120.0, 0.0, 500.0)
        self.neutral_after_ms = _as_float(self.neutral_after_ms, 500.0, 50.0, 5000.0)
        self.neutral_blend_ms = _as_float(self.neutral_blend_ms, 350.0, 20.0, 3000.0)
        self.interp_smoothing_ms = _as_float(self.interp_smoothing_ms, 40.0, 5.0, 300.0)
        self.heartbeat_s = _as_float(self.heartbeat_s, 1.0, 0.0, 10.0)
        self.vrchat_head_range_deg = _as_float(self.vrchat_head_range_deg, 60.0, 10.0, 180.0)
        self.vmc_port = _as_int(self.vmc_port, 39539, 1, 65535)
        self.vrchat_port = _as_int(self.vrchat_port, 9000, 1, 65535)
        self.json_udp_port = _as_int(self.json_udp_port, 39540, 1, 65535)
        if self.vmc_blendshape_set not in ("arkit", "openxr"):
            self.vmc_blendshape_set = "arkit"
        prefix = str(self.vrchat_prefix or "/avatar/parameters/").strip()
        if not prefix.startswith("/"):
            prefix = "/" + prefix
        if not prefix.endswith("/"):
            prefix += "/"
        self.vrchat_prefix = prefix
        if self.stage3d_quality not in ("standard", "high"):
            self.stage3d_quality = "standard"
        if self.gpu_delegate not in ("cpu", "cuda", "directml"):
            self.gpu_delegate = "cpu"
        if self.gnm_model_variant not in ("edge_xxs", "vit_large"):
            self.gnm_model_variant = "edge_xxs"
        if self.stage_background not in ("chroma_green", "chroma_blue", "dark"):
            self.stage_background = "chroma_green"
        self.ws_bridge_port = _as_int(self.ws_bridge_port, 39540, 1, 65535)
        if not isinstance(self.avatar_studio, dict):
            self.avatar_studio = {}
        self.head_sign_yaw = 1.0 if _as_float(self.head_sign_yaw, 1.0) >= 0 else -1.0
        self.head_sign_pitch = 1.0 if _as_float(self.head_sign_pitch, 1.0) >= 0 else -1.0
        self.head_sign_roll = 1.0 if _as_float(self.head_sign_roll, 1.0) >= 0 else -1.0
        if not isinstance(self.calibration, dict):
            self.calibration = {}
        return warnings

    # ------------------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: Optional[Mapping[str, Any]]) -> Tuple["TrackerSettings", List[str]]:
        settings = cls()
        warnings: List[str] = []
        if not isinstance(data, Mapping):
            return settings, ["설정 데이터가 객체가 아니어서 기본값을 사용합니다"]
        # Start from defaults, apply known keys with type coercion
        for f in dataclasses.fields(cls):
            if f.name not in data:
                continue
            raw = data[f.name]
            cur = getattr(settings, f.name)
            if isinstance(cur, bool):
                setattr(settings, f.name, _as_bool(raw, cur))
            elif isinstance(cur, int):
                setattr(settings, f.name, _as_int(raw, cur))
            elif isinstance(cur, float):
                setattr(settings, f.name, _as_float(raw, cur))
            elif isinstance(cur, dict):
                setattr(settings, f.name, dict(raw) if isinstance(raw, Mapping) else {})
            else:
                setattr(settings, f.name, _as_str(raw, cur))
        settings.config_version = CONFIG_VERSION
        warnings.extend(settings.normalize())
        return settings, warnings


# ---------------------------------------------------------------------------
# File helpers
# ---------------------------------------------------------------------------
def default_config_path(base_dir: Union[str, Path]) -> Path:
    return Path(base_dir) / "config.json"


def load_config(path: Union[str, Path]) -> Tuple[TrackerSettings, List[str]]:
    """Load JSON settings. Never raises on broken files — recovers with defaults."""
    p = Path(path)
    warnings: List[str] = []
    if not p.is_file():
        return TrackerSettings(), warnings
    try:
        text = p.read_text(encoding="utf-8-sig")
    except OSError as exc:
        warnings.append(f"설정 파일을 읽지 못했습니다({exc}); 기본값 사용")
        return TrackerSettings(), warnings
    try:
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError("top-level JSON must be an object")
    except (ValueError, TypeError) as exc:
        backup = p.with_name(f"{p.name}.broken-{time.strftime('%Y%m%d-%H%M%S')}")
        try:
            shutil.copyfile(p, backup)
            warnings.append(f"깨진 config.json을 백업({backup.name})하고 기본값으로 복구했습니다: {exc}")
        except OSError:
            warnings.append(f"깨진 config.json을 백업하지 못했지만 기본값으로 복구했습니다: {exc}")
        return TrackerSettings(), warnings
    settings, w = TrackerSettings.from_dict(data)
    warnings.extend(w)
    return settings, warnings


def save_config(path: Union[str, Path], settings: TrackerSettings) -> None:
    """Atomic JSON write (UTF-8, pretty, Korean readable)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = settings.to_dict()
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)


def merge_settings(base: TrackerSettings, patch: Mapping[str, Any]) -> TrackerSettings:
    """Return a copy of base with patch applied (unknown keys ignored)."""
    d = base.to_dict()
    for k, v in patch.items():
        if k in d:
            d[k] = v
    out, _ = TrackerSettings.from_dict(d)
    return out
