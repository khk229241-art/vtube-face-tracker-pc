"""정면 중립 캘리브레이션 + 표정 민감도/데드존/클램프.

* 머리 `yaw/pitch/roll` 오프셋(정면 기준점)을 빼고 민감도·데드존을 적용한다.
* 표정 블렌드셰이프는 (중립 기준값 차감 → 민감도 → 데드존 → 0.0~1.0 클램프)
  순서로 정규화한다.
"""

from __future__ import annotations

import math
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .pose_math import clamp, is_finite_number, sanitize_float

HEAD_AXES = ("yaw", "pitch", "roll")


class Calibrator:
    def __init__(
        self,
        head_offsets: Optional[Mapping[str, float]] = None,
        blend_neutral: Optional[Mapping[str, float]] = None,
        blend_sensitivity: float = 1.0,
        per_blend_sensitivity: Optional[Mapping[str, float]] = None,
        head_sensitivity: float = 1.0,
        deadzone: float = 0.03,
        head_deadzone_deg: float = 0.0,
        angle_limit_deg: float = 60.0,
    ) -> None:
        self.head_offsets: Dict[str, float] = {k: 0.0 for k in HEAD_AXES}
        if head_offsets:
            for k in HEAD_AXES:
                self.head_offsets[k] = sanitize_float(head_offsets.get(k, 0.0))
        self.blend_neutral: Dict[str, float] = {}
        if blend_neutral:
            for k, v in blend_neutral.items():
                if isinstance(k, str) and is_finite_number(v):
                    self.blend_neutral[k] = float(v)
        self.blend_sensitivity = max(0.0, sanitize_float(blend_sensitivity, 1.0))
        self.per_blend_sensitivity: Dict[str, float] = {}
        if per_blend_sensitivity:
            for k, v in per_blend_sensitivity.items():
                if isinstance(k, str) and is_finite_number(v):
                    self.per_blend_sensitivity[k] = max(0.0, float(v))
        self.head_sensitivity = max(0.0, sanitize_float(head_sensitivity, 1.0))
        self.deadzone = clamp(sanitize_float(deadzone, 0.0), 0.0, 0.9)
        self.head_deadzone_deg = max(0.0, sanitize_float(head_deadzone_deg, 0.0))
        self.angle_limit_deg = max(1.0, sanitize_float(angle_limit_deg, 60.0))
        self._neutral_captured = False

    # ------------------------------------------------------------------
    # Calibration capture
    # ------------------------------------------------------------------
    def capture_neutral(
        self,
        head_samples: Sequence[Tuple[float, float, float]],
        blend_samples: Sequence[Mapping[str, float]],
    ) -> None:
        """Capture the frontal neutral reference from short samples (e.g. 1 s)."""
        valid = [
            s
            for s in head_samples
            if len(s) == 3 and all(is_finite_number(v) for v in s)
        ]
        if valid:
            n = float(len(valid))
            self.head_offsets = {
                "yaw": sum(float(s[0]) for s in valid) / n,
                "pitch": sum(float(s[1]) for s in valid) / n,
                "roll": sum(float(s[2]) for s in valid) / n,
            }
        totals: Dict[str, float] = {}
        counts: Dict[str, int] = {}
        for sample in blend_samples:
            for k, v in sample.items():
                if not is_finite_number(v):
                    continue
                totals[k] = totals.get(k, 0.0) + float(v)
                counts[k] = counts.get(k, 0) + 1
        self.blend_neutral = {k: totals[k] / counts[k] for k in totals if counts[k] > 0}
        self._neutral_captured = True

    def set_head_offsets(self, yaw: float, pitch: float, roll: float) -> None:
        self.head_offsets = {
            "yaw": sanitize_float(yaw),
            "pitch": sanitize_float(pitch),
            "roll": sanitize_float(roll),
        }

    def reset(self) -> None:
        self.head_offsets = {k: 0.0 for k in HEAD_AXES}
        self.blend_neutral = {}
        self._neutral_captured = False

    @property
    def is_calibrated(self) -> bool:
        if self._neutral_captured:
            return True
        if any(abs(v) > 1e-6 for v in self.head_offsets.values()):
            return True
        return any(abs(v) > 1e-6 for v in self.blend_neutral.values())

    # ------------------------------------------------------------------
    # Apply
    # ------------------------------------------------------------------
    def apply_head(
        self,
        yaw: float,
        pitch: float,
        roll: float,
        sensitivity: Optional[float] = None,
        deadzone_deg: Optional[float] = None,
        limit_deg: Optional[float] = None,
    ) -> Tuple[float, float, float]:
        sens = self.head_sensitivity if sensitivity is None else max(0.0, sanitize_float(sensitivity, 1.0))
        dz = self.head_deadzone_deg if deadzone_deg is None else max(0.0, sanitize_float(deadzone_deg, 0.0))
        lim = self.angle_limit_deg if limit_deg is None else max(1.0, sanitize_float(limit_deg, 60.0))
        out: List[float] = []
        for axis, raw in zip(HEAD_AXES, (yaw, pitch, roll)):
            v = sanitize_float(raw) - self.head_offsets.get(axis, 0.0)
            v *= sens
            if dz > 0.0:
                if abs(v) <= dz:
                    v = 0.0
                else:
                    v = math.copysign(abs(v) - dz, v)
            out.append(clamp(v, -lim, lim))
        return out[0], out[1], out[2]

    def apply_blend(
        self,
        name: str,
        value: float,
        sensitivity: Optional[float] = None,
        deadzone: Optional[float] = None,
    ) -> float:
        base_sens = self.blend_sensitivity if sensitivity is None else max(0.0, sanitize_float(sensitivity, 1.0))
        sens = base_sens * self.per_blend_sensitivity.get(name, 1.0)
        dz = self.deadzone if deadzone is None else clamp(sanitize_float(deadzone, 0.0), 0.0, 0.9)
        v = sanitize_float(value) - self.blend_neutral.get(name, 0.0)
        if v <= 0.0:
            return 0.0
        v *= sens
        if dz > 0.0:
            if v <= dz:
                return 0.0
            v = (v - dz) / (1.0 - dz)
        return clamp(v, 0.0, 1.0)

    def apply_blends(
        self,
        blends: Mapping[str, float],
        sensitivity: Optional[float] = None,
        deadzone: Optional[float] = None,
    ) -> Dict[str, float]:
        return {
            k: self.apply_blend(k, v, sensitivity=sensitivity, deadzone=deadzone)
            for k, v in blends.items()
        }

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def to_dict(self) -> Dict[str, object]:
        return {
            "head_offsets": dict(self.head_offsets),
            "blend_neutral": dict(self.blend_neutral),
            "blend_sensitivity": self.blend_sensitivity,
            "per_blend_sensitivity": dict(self.per_blend_sensitivity),
            "head_sensitivity": self.head_sensitivity,
            "deadzone": self.deadzone,
            "head_deadzone_deg": self.head_deadzone_deg,
            "angle_limit_deg": self.angle_limit_deg,
            "neutral_captured": self._neutral_captured,
        }

    @classmethod
    def from_dict(cls, data: Optional[Mapping[str, object]]) -> "Calibrator":
        if not isinstance(data, Mapping):
            return cls()
        cal = cls(
            head_offsets=data.get("head_offsets"),  # type: ignore[arg-type]
            blend_neutral=data.get("blend_neutral"),  # type: ignore[arg-type]
            blend_sensitivity=data.get("blend_sensitivity", 1.0),  # type: ignore[arg-type]
            per_blend_sensitivity=data.get("per_blend_sensitivity"),  # type: ignore[arg-type]
            head_sensitivity=data.get("head_sensitivity", 1.0),  # type: ignore[arg-type]
            deadzone=data.get("deadzone", 0.03),  # type: ignore[arg-type]
            head_deadzone_deg=data.get("head_deadzone_deg", 0.0),  # type: ignore[arg-type]
            angle_limit_deg=data.get("angle_limit_deg", 60.0),  # type: ignore[arg-type]
        )
        cal._neutral_captured = bool(data.get("neutral_captured", False))
        return cal

    def copy_from(self, other: "Calibrator") -> None:
        self.head_offsets = dict(other.head_offsets)
        self.blend_neutral = dict(other.blend_neutral)
        self.blend_sensitivity = other.blend_sensitivity
        self.per_blend_sensitivity = dict(other.per_blend_sensitivity)
        self.head_sensitivity = other.head_sensitivity
        self.deadzone = other.deadzone
        self.head_deadzone_deg = other.head_deadzone_deg
        self.angle_limit_deg = other.angle_limit_deg
        self._neutral_captured = other._neutral_captured


def mean_offsets(samples: Iterable[Tuple[float, float, float]]) -> Tuple[float, float, float]:
    """Utility: arithmetic mean of (yaw, pitch, roll) tuples."""
    total_y = total_p = total_r = 0.0
    n = 0
    for s in samples:
        if len(s) != 3 or not all(is_finite_number(v) for v in s):
            continue
        total_y += float(s[0])
        total_p += float(s[1])
        total_r += float(s[2])
        n += 1
    if n == 0:
        return 0.0, 0.0, 0.0
    return total_y / n, total_p / n, total_r / n
