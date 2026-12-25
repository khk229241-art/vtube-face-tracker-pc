"""성능 프리셋(저사양 / 일반 / 고사양) · 기능별 ON/OFF · 자동 부하 조절.

프리셋은 "추천 초기값 묶음"일 뿐이며, 적용 후 사용자가 어떤 항목이든 개별
조절할 수 있다(강제 잠금 없음). 개별 값이 프리셋 기본값과 달라지면
`is_custom()`이 True가 되어 UI 배지에 "· 사용자 조정"을 표시한다.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, Mapping, Optional, Tuple

from .openxr_arkit_mapper import ARKIT_52, ARKIT_TO_OPENXR, OPENXR_68

# ---------------------------------------------------------------------------
# Blendshape tiers
# ---------------------------------------------------------------------------
LOW_12: Tuple[str, ...] = (
    "eyeBlinkLeft",
    "eyeBlinkRight",
    "eyeSquintLeft",
    "eyeSquintRight",
    "jawOpen",
    "mouthSmileLeft",
    "mouthSmileRight",
    "mouthFrownLeft",
    "mouthFrownRight",
    "browInnerUp",
    "browDownLeft",
    "browDownRight",
)

_STANDARD_EXTRA_12: Tuple[str, ...] = (
    "browOuterUpLeft",
    "browOuterUpRight",
    "eyeWideLeft",
    "eyeWideRight",
    "eyeLookUpLeft",
    "eyeLookUpRight",
    "eyeLookDownLeft",
    "eyeLookDownRight",
    "mouthFunnel",
    "mouthPucker",
    "cheekSquintLeft",
    "cheekSquintRight",
)

STANDARD_24: Tuple[str, ...] = LOW_12 + _STANDARD_EXTRA_12

TIERS: Tuple[int, ...] = (12, 24, 52, 68)
TIER_LABELS: Dict[int, str] = {
    12: "핵심 12표정",
    24: "24표정",
    52: "전체 52표정",
    68: "52표정 + OpenXR 68",
}
TIER_SETS: Dict[int, Tuple[str, ...]] = {
    12: LOW_12,
    24: STANDARD_24,
    52: ARKIT_52,
    68: ARKIT_52,  # 68 = ARKit 52 전부 + OpenXR 68을 추가로 산출
}

# ---------------------------------------------------------------------------
# Feature categories (feature toggle keys -> ARKit blendshapes)
# ---------------------------------------------------------------------------
EYE_BLENDSHAPES: Tuple[str, ...] = (
    # brows (5)
    "browDownLeft",
    "browDownRight",
    "browInnerUp",
    "browOuterUpLeft",
    "browOuterUpRight",
    # eyes (14)
    "eyeBlinkLeft",
    "eyeBlinkRight",
    "eyeLookDownLeft",
    "eyeLookDownRight",
    "eyeLookInLeft",
    "eyeLookInRight",
    "eyeLookOutLeft",
    "eyeLookOutRight",
    "eyeLookUpLeft",
    "eyeLookUpRight",
    "eyeSquintLeft",
    "eyeSquintRight",
    "eyeWideLeft",
    "eyeWideRight",
)

MOUTH_BLENDSHAPES: Tuple[str, ...] = (
    "jawForward",
    "jawLeft",
    "jawOpen",
    "jawRight",
    "mouthClose",
    "mouthFrownLeft",
    "mouthFrownRight",
    "mouthFunnel",
    "mouthLeft",
    "mouthPucker",
    "mouthRight",
    "mouthSmileLeft",
    "mouthSmileRight",
    "tongueOut",
)

MICRO_BLENDSHAPES: Tuple[str, ...] = (
    "cheekPuff",
    "cheekSquintLeft",
    "cheekSquintRight",
    "mouthDimpleLeft",
    "mouthDimpleRight",
    "mouthLowerDownLeft",
    "mouthLowerDownRight",
    "mouthPressLeft",
    "mouthPressRight",
    "mouthRollLower",
    "mouthRollUpper",
    "mouthShrugLower",
    "mouthShrugUpper",
    "mouthStretchLeft",
    "mouthStretchRight",
    "mouthUpperUpLeft",
    "mouthUpperUpRight",
    "noseSneerLeft",
    "noseSneerRight",
)

FEATURE_KEYS: Tuple[str, ...] = (
    "enable_head_pose",
    "enable_eye_tracking",
    "enable_mouth_expression",
    "enable_micro_expressions",
    "enable_preview",
)

FEATURE_LABELS: Dict[str, str] = {
    "enable_head_pose": "고개 회전",
    "enable_eye_tracking": "눈·눈썹 (깜빡임·시선)",
    "enable_mouth_expression": "입·턱 표정",
    "enable_micro_expressions": "미세 표정 (볼·코·입술)",
    "enable_preview": "미리보기 화면",
    "enable_interpolation": "자동 보간 (끊김 채움)",
    "auto_quality_scale": "자동 부하 하향",
}

_FEATURE_FOR_ARKIT: Dict[str, str] = {}
for _n in EYE_BLENDSHAPES:
    _FEATURE_FOR_ARKIT[_n] = "enable_eye_tracking"
for _n in MOUTH_BLENDSHAPES:
    _FEATURE_FOR_ARKIT[_n] = "enable_mouth_expression"
for _n in MICRO_BLENDSHAPES:
    _FEATURE_FOR_ARKIT[_n] = "enable_micro_expressions"


def arkit_feature(name: str) -> str:
    """ARKit blendshape -> 담당 기능 토글 키."""
    return _FEATURE_FOR_ARKIT.get(name, "enable_micro_expressions")


def openxr_feature(name: str) -> str:
    """OpenXR 채널 -> 담당 기능 토글 키 (ARKit 원본이 있으면 그 분류를 따른다)."""
    for arkit, dsts in ARKIT_TO_OPENXR.items():
        for dst, _ in dsts:
            if dst == name:
                return arkit_feature(arkit)
    if name.startswith(("eyes_", "eye_", "brow_", "inner_brow", "outer_brow", "upper_lid", "lid_")):
        return "enable_eye_tracking"
    if name.startswith(("jaw_", "tongue_", "mouth_")) or name in ("lips_toward",):
        return "enable_mouth_expression"
    if name.startswith(("lip_pucker", "lip_funneler", "lip_stretcher", "lip_corner")):
        return "enable_mouth_expression"
    return "enable_micro_expressions"


def feature_enabled(feature_key: str, features: Mapping[str, bool]) -> bool:
    return bool(features.get(feature_key, True))


def active_arkit_names(tier: int, features: Mapping[str, bool]) -> Tuple[str, ...]:
    """tier 집합 ∩ 기능 ON 필터. 순서는 원본 tier 순서 유지."""
    names = TIER_SETS.get(int(tier), ARKIT_52)
    return tuple(n for n in names if feature_enabled(arkit_feature(n), features))


def active_openxr_names(features: Mapping[str, bool]) -> Tuple[str, ...]:
    return tuple(n for n in OPENXR_68 if feature_enabled(openxr_feature(n), features))


# ---------------------------------------------------------------------------
# Performance presets (추천 초기값 묶음)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class PerformancePreset:
    key: str
    label: str
    width: int
    height: int
    fps: int
    blendshape_tier: int
    enable_preview: bool
    delta_threshold: float
    smoothing_min_cutoff: float
    smoothing_beta: float


PRESETS: Dict[str, PerformancePreset] = {
    "low": PerformancePreset(
        key="low",
        label="저사양",
        width=320,
        height=240,
        fps=15,
        blendshape_tier=12,
        enable_preview=False,
        delta_threshold=0.025,
        smoothing_min_cutoff=2.0,
        smoothing_beta=0.05,
    ),
    "standard": PerformancePreset(
        key="standard",
        label="일반",
        width=480,
        height=360,
        fps=30,
        blendshape_tier=24,
        enable_preview=True,
        delta_threshold=0.012,
        smoothing_min_cutoff=1.5,
        smoothing_beta=0.07,
    ),
    "high": PerformancePreset(
        key="high",
        label="고사양",
        width=640,
        height=480,
        fps=60,
        blendshape_tier=68,  # ARKit 52 + OpenXR 68 풀 매핑
        enable_preview=True,
        delta_threshold=0.005,
        smoothing_min_cutoff=1.0,
        smoothing_beta=0.10,
    ),
}

PRESET_ORDER: Tuple[str, ...] = ("low", "standard", "high")
PRESET_ALIASES: Dict[str, str] = {
    "potato": "low",
    "low": "low",
    "standard": "standard",
    "balanced": "standard",
    "medium": "standard",
    "normal": "standard",
    "high": "high",
    "ultra": "high",
    "저사양": "low",
    "일반": "standard",
    "고사양": "high",
}

# 프리셋이 결정하는(추천 초기값) 필드 목록
PRESET_FIELDS: Tuple[str, ...] = (
    "width",
    "height",
    "fps",
    "blendshape_tier",
    "enable_preview",
    "delta_threshold",
    "smoothing_min_cutoff",
    "smoothing_beta",
)

RESOLUTIONS: Tuple[Tuple[int, int], ...] = (
    (320, 240),
    (480, 360),
    (640, 480),
    (1280, 720),
)


def normalize_preset_key(key: object) -> str:
    if isinstance(key, str):
        k = key.strip().lower()
        if k in PRESET_ALIASES:
            return PRESET_ALIASES[k]
    return "standard"


def get_preset(key: object) -> PerformancePreset:
    return PRESETS[normalize_preset_key(key)]


def preset_values(key: object) -> Dict[str, object]:
    p = get_preset(key)
    return {f: getattr(p, f) for f in PRESET_FIELDS}


def step_down(current_key: object, floor_key: str = "low") -> Optional[str]:
    """Return the next lower preset key, or None if already at/below the floor."""
    cur = normalize_preset_key(current_key)
    fl = normalize_preset_key(floor_key)
    idx = PRESET_ORDER.index(cur)
    floor_idx = PRESET_ORDER.index(fl)
    if idx <= floor_idx:
        return None
    return PRESET_ORDER[idx - 1]


def step_up(current_key: object) -> Optional[str]:
    cur = normalize_preset_key(current_key)
    idx = PRESET_ORDER.index(cur)
    return PRESET_ORDER[idx + 1] if idx + 1 < len(PRESET_ORDER) else None


# ---------------------------------------------------------------------------
# Auto quality controller
# ---------------------------------------------------------------------------
class AutoQualityController:
    """최근 `window`프레임 평균 처리 시간이 프레임 예산의 `budget_ratio`를
    넘으면 자동으로 1단계 하향한다. 하향만 수행하며(자동 상향 없음),
    `floor_key`(기본 low) 아래로는 내려가지 않는다. 사용자가 직접 프리셋을
    다시 고르면 그 값을 존중한다(수동 복귀)."""

    def __init__(
        self,
        window: int = 30,
        budget_ratio: float = 0.85,
        floor_key: str = "low",
        cooldown_s: float = 3.0,
    ) -> None:
        self.window = max(2, int(window))
        self.budget_ratio = min(max(float(budget_ratio), 0.1), 2.0)
        self.floor_key = normalize_preset_key(floor_key)
        self.cooldown_s = max(0.0, float(cooldown_s))
        self._samples: Deque[float] = deque(maxlen=self.window)
        self._last_change: float = -1e18
        self.events: int = 0

    def reset(self) -> None:
        self._samples.clear()
        self._last_change = -1e18
        self.events = 0

    def clear_window(self) -> None:
        self._samples.clear()

    @property
    def sample_count(self) -> int:
        return len(self._samples)

    @property
    def mean_ms(self) -> Optional[float]:
        if not self._samples:
            return None
        return sum(self._samples) / len(self._samples)

    def update(
        self,
        frame_ms: float,
        target_fps: float,
        current_key: object,
        now: Optional[float] = None,
    ) -> Optional[str]:
        """Add one frame timing sample. Returns the new (lower) preset key when a
        downgrade should be applied, otherwise None."""
        try:
            ms = float(frame_ms)
            fps = float(target_fps)
        except (TypeError, ValueError):
            return None
        if not (ms == ms) or ms < 0 or ms == float("inf"):
            return None
        if fps <= 0:
            return None
        cur = normalize_preset_key(current_key)
        # At the floor: nothing lower exists → stay stable.
        if step_down(cur, self.floor_key) is None:
            self._samples.append(ms)
            return None
        t = float(now) if now is not None else 0.0
        self._samples.append(ms)
        if len(self._samples) < self.window:
            return None
        mean = sum(self._samples) / len(self._samples)
        budget = 1000.0 / fps
        if mean <= budget * self.budget_ratio:
            return None
        if t - self._last_change < self.cooldown_s and self._last_change > -1e17:
            return None
        lower = step_down(cur, self.floor_key)
        if lower is None:
            return None
        self._samples.clear()
        self._last_change = t
        self.events += 1
        return lower

    def snapshot(self) -> Dict[str, object]:
        return {
            "window": self.window,
            "budget_ratio": self.budget_ratio,
            "floor_key": self.floor_key,
            "sample_count": self.sample_count,
            "mean_ms": self.mean_ms,
            "events": self.events,
        }


# ---------------------------------------------------------------------------
# Badge helper
# ---------------------------------------------------------------------------
def is_custom_settings(settings) -> bool:
    """True if any preset-controlled field differs from the selected preset."""
    preset = get_preset(getattr(settings, "preset", "standard"))
    for f in PRESET_FIELDS:
        default = getattr(preset, f)
        actual = getattr(settings, f, default)
        if isinstance(default, bool):
            if bool(actual) != default:
                return True
        elif isinstance(default, int):
            try:
                if int(actual) != default:
                    return True
            except (TypeError, ValueError):
                return True
        else:
            try:
                if abs(float(actual) - float(default)) > 1e-9:
                    return True
            except (TypeError, ValueError):
                return True
    return False


def badge_text(settings) -> str:
    preset = get_preset(getattr(settings, "preset", "standard"))
    if is_custom_settings(settings):
        return f"{preset.label} · 사용자 조정"
    return preset.label
