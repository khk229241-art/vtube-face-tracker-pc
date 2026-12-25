"""속도 기반 감쇠 보간 (Velocity-Damped Extrapolation & Interpolation).

저FPS(15/30fps) 입력이나 웹캠 프레임 드롭 시에도 목표 출력 주기(기본 60Hz)로
사이 프레임을 부드럽게 채워 넣는다.

동작 요약
----------
1. 직전 2개 실제 프레임에서 각 블렌드셰이프·머리 회전의 속도를 추정한다
   (속도는 `max_*_velocity`로 상한 클램프 → 급발진 오버슈트 억제).
2. 마지막 실제 프레임 이후 경과 시간에 대해 **포화형 외삽**을 적용한다:
       offset = extrapolation * tau * (1 - exp(-dt_e / tau)),  dt_e <= max_extrapolate_ms
   `extrapolation`(0~1) 감쇠 계수로 예측이 무한정 커지지 않는다.
3. 출력은 목표값을 `smooth_ms` 시상수(지수 스무딩)로 따라가므로, 새 프레임이
   도착할 때의 계단 점프가 여러 출력 틱에 나뉘어 완화된다.
4. 마지막 실제 얼굴 감지 후 `neutral_after_ms`(기본 500ms)가 지나면 중립 자세
   (블렌드셰이프 0, 머리 0°=정면)로 `neutral_blend_ms` 시상수로 부드럽게 복귀한다.
5. `NaN`/`Inf`/비정상 시간은 모두 방어하고 출력은 항상 [0.0, 1.0]·각도 한계로
   클램프한다.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Mapping, Optional

from .pose_math import clamp, is_finite_number, sanitize_float

_DEFAULTS = dict(
    output_hz=60.0,
    enabled=True,
    extrapolation=0.85,
    extrapolation_tau_ms=60.0,
    max_extrapolate_ms=120.0,
    neutral_after_ms=500.0,
    neutral_blend_ms=350.0,
    smooth_ms=40.0,
    max_blend_velocity=4.0,
    max_head_velocity=240.0,
    angle_limit_deg=60.0,
    snap_epsilon=1e-4,
)

_HEAD_KEYS = ("__yaw__", "__pitch__", "__roll__")


@dataclass
class InterpOutput:
    blendshapes: Dict[str, float] = field(default_factory=dict)
    head_yaw: float = 0.0
    head_pitch: float = 0.0
    head_roll: float = 0.0
    face_found: bool = False

    def copy(self) -> "InterpOutput":
        return InterpOutput(
            blendshapes=dict(self.blendshapes),
            head_yaw=self.head_yaw,
            head_pitch=self.head_pitch,
            head_roll=self.head_roll,
            face_found=self.face_found,
        )


class FrameInterpolator:
    def __init__(self, **kwargs) -> None:
        self.configure(**kwargs)
        self.reset()

    # ------------------------------------------------------------------
    # configuration
    # ------------------------------------------------------------------
    def configure(self, **kwargs) -> None:
        for key, default in _DEFAULTS.items():
            if key in kwargs and kwargs[key] is not None:
                value = kwargs[key]
                if key == "enabled":
                    value = bool(value)
                elif key == "snap_epsilon":
                    value = max(0.0, sanitize_float(value, default))
                else:
                    value = max(0.0, sanitize_float(value, default))
                setattr(self, key, value)
            elif not hasattr(self, key):
                setattr(self, key, default)
        # Hard guards for nonsensical values
        if self.output_hz <= 0:
            self.output_hz = 60.0
        if self.extrapolation_tau_ms <= 0:
            self.extrapolation_tau_ms = 1.0
        if self.neutral_blend_ms <= 0:
            self.neutral_blend_ms = 1.0
        if self.smooth_ms <= 0:
            self.smooth_ms = 1.0
        if self.angle_limit_deg <= 0:
            self.angle_limit_deg = 60.0

    def reset(self) -> None:
        """Forget all samples and return to neutral."""
        self._keys: set = set()
        self._last: Optional[tuple] = None  # (t, dict, yaw, pitch, roll)
        self._prev: Optional[tuple] = None
        self._vel: Dict[str, float] = {k: 0.0 for k in _HEAD_KEYS}
        self._cur: Dict[str, float] = {k: 0.0 for k in _HEAD_KEYS}
        self._has_sample = False
        self._last_tick: Optional[float] = None
        self._last_found = False

    def set_keys(self, keys) -> None:
        """Declare the active blendshape channels (drops filters for removed keys)."""
        new_keys = set(keys)
        if new_keys == self._keys:
            return
        for k in list(self._keys - new_keys):
            self._cur.pop(k, None)
            self._vel.pop(k, None)
        for k in new_keys - self._keys:
            self._cur.setdefault(k, 0.0)
            self._vel.setdefault(k, 0.0)
        self._keys = new_keys
        if self._last is not None:
            self._last = (
                self._last[0],
                {k: self._last[1].get(k, 0.0) for k in new_keys},
                self._last[2],
                self._last[3],
                self._last[4],
            )
        if self._prev is not None:
            self._prev = (
                self._prev[0],
                {k: self._prev[1].get(k, 0.0) for k in new_keys},
                self._prev[2],
                self._prev[3],
                self._prev[4],
            )

    # ------------------------------------------------------------------
    # real samples
    # ------------------------------------------------------------------
    def _clean_blends(self, blendshapes: Mapping[str, float]) -> Dict[str, float]:
        cleaned: Dict[str, float] = {}
        for k in self._keys | set(blendshapes.keys()):
            raw = blendshapes.get(k, 0.0)
            if not is_finite_number(raw):
                prev = self._last[1].get(k, 0.0) if self._last is not None else 0.0
                cleaned[k] = clamp(prev, 0.0, 1.0)
            else:
                cleaned[k] = clamp(float(raw), 0.0, 1.0)
        return cleaned

    def push_sample(
        self,
        t: float,
        blendshapes: Mapping[str, float],
        head_yaw: float = 0.0,
        head_pitch: float = 0.0,
        head_roll: float = 0.0,
    ) -> None:
        """Register a real (face found) frame at time t seconds."""
        if not is_finite_number(t):
            return
        t = float(t)
        blends = self._clean_blends(blendshapes)
        self._keys |= set(blends.keys())
        lim = self.angle_limit_deg
        yaw = clamp(sanitize_float(head_yaw), -lim, lim)
        pitch = clamp(sanitize_float(head_pitch), -lim, lim)
        roll = clamp(sanitize_float(head_roll), -lim, lim)

        if self._last is None:
            self._last = (t, blends, yaw, pitch, roll)
            self._has_sample = True
            self._last_found = True
            # First sample snaps the output so the avatar starts in the right pose.
            for k, v in blends.items():
                self._cur[k] = v
            self._cur["__yaw__"], self._cur["__pitch__"], self._cur["__roll__"] = yaw, pitch, roll
            self._vel = {k: 0.0 for k in self._cur}
            if self._last_tick is None:
                self._last_tick = t
            return

        t_prev, blends_prev, yaw_prev, pitch_prev, roll_prev = self._last
        dt = t - t_prev
        if dt <= 1e-6 or not math.isfinite(dt):
            # 같은 타임스탬프 중복 프레임: 값만 교체하고 속도는 유지
            self._last = (t_prev, blends, yaw, pitch, roll)
            return

        mbv = self.max_blend_velocity
        mhv = self.max_head_velocity

        def _vel(prev_v: float, new_v: float, limit: float) -> float:
            v = (new_v - prev_v) / dt
            if not math.isfinite(v):
                return 0.0
            return clamp(v, -limit, limit)

        new_vel: Dict[str, float] = {}
        for k, v in blends.items():
            new_vel[k] = _vel(blends_prev.get(k, 0.0), v, mbv)
        new_vel["__yaw__"] = _vel(yaw_prev, yaw, mhv)
        new_vel["__pitch__"] = _vel(pitch_prev, pitch, mhv)
        new_vel["__roll__"] = _vel(roll_prev, roll, mhv)

        self._prev = (t_prev, blends_prev, yaw_prev, pitch_prev, roll_prev)
        self._last = (t, blends, yaw, pitch, roll)
        self._vel = new_vel
        self._has_sample = True
        self._last_found = True

    def mark_lost(self, t: Optional[float] = None) -> None:
        """Optional hint that the tracker lost the face (neutral return is time-based)."""
        self._last_found = False

    # ------------------------------------------------------------------
    # output sampling
    # ------------------------------------------------------------------
    def _neutral_snap(self) -> None:
        for k in self._cur:
            self._cur[k] = 0.0
        self._cur["__yaw__"] = 0.0
        self._cur["__pitch__"] = 0.0
        self._cur["__roll__"] = 0.0

    def _output_dict(self, face_found: bool) -> InterpOutput:
        eps = self.snap_epsilon
        blends: Dict[str, float] = {}
        for k in self._keys:
            v = self._cur.get(k, 0.0)
            if not math.isfinite(v):
                v = 0.0
            if eps and abs(v) < eps:
                v = 0.0
            blends[k] = clamp(v, 0.0, 1.0)
        return InterpOutput(
            blendshapes=blends,
            head_yaw=clamp(self._cur.get("__yaw__", 0.0), -self.angle_limit_deg, self.angle_limit_deg),
            head_pitch=clamp(self._cur.get("__pitch__", 0.0), -self.angle_limit_deg, self.angle_limit_deg),
            head_roll=clamp(self._cur.get("__roll__", 0.0), -self.angle_limit_deg, self.angle_limit_deg),
            face_found=face_found,
        )

    def sample(self, now: float) -> InterpOutput:
        if not is_finite_number(now):
            return self._output_dict(self._last_found and self._has_sample)
        now = float(now)

        if not self._has_sample or self._last is None:
            self._last_tick = now if self._last_tick is None else max(self._last_tick, now)
            return InterpOutput(blendshapes={k: 0.0 for k in self._keys}, face_found=False)

        if self._last_tick is None:
            self._last_tick = now
        dt_out = now - self._last_tick
        if dt_out < 0.0 or not math.isfinite(dt_out):
            dt_out = 0.0
        self._last_tick = max(self._last_tick, now)

        t1, blends1, yaw1, pitch1, roll1 = self._last
        since = now - t1
        if since < 0.0 or not math.isfinite(since):
            since = 0.0

        neutral_after_s = self.neutral_after_ms / 1000.0

        if not self.enabled:
            # 보간 OFF: 마지막 실제 프레임 값을 그대로 유지, 오래 미감지 시 중립 스냅
            if since > neutral_after_s:
                self._neutral_snap()
                return self._output_dict(False)
            for k in self._keys:
                self._cur[k] = clamp(blends1.get(k, 0.0), 0.0, 1.0)
            self._cur["__yaw__"], self._cur["__pitch__"], self._cur["__roll__"] = yaw1, pitch1, roll1
            return self._output_dict(True)

        if since > neutral_after_s:
            # 중립 자세로 부드럽게 감쇠 복귀
            tau_n = self.neutral_blend_ms / 1000.0
            alpha_n = 1.0 if dt_out <= 0.0 else 1.0 - math.exp(-dt_out / tau_n)
            for k in self._cur:
                self._cur[k] = self._cur[k] * (1.0 - alpha_n)
            return self._output_dict(False)

        dt_e = min(since, self.max_extrapolate_ms / 1000.0)
        tau_e = self.extrapolation_tau_ms / 1000.0
        if dt_e <= 0.0:
            gain = 0.0
        else:
            gain = self.extrapolation * tau_e * (1.0 - math.exp(-dt_e / tau_e))

        tau_s = self.smooth_ms / 1000.0
        alpha_s = 1.0 if dt_out <= 0.0 else 1.0 - math.exp(-dt_out / tau_s)
        alpha_s = clamp(alpha_s, 0.0, 1.0)

        lim = self.angle_limit_deg
        for k in self._keys:
            v1 = blends1.get(k, 0.0)
            vel = self._vel.get(k, 0.0)
            target = clamp(v1 + vel * gain, 0.0, 1.0)
            cur = self._cur.get(k, 0.0)
            nxt = cur + (target - cur) * alpha_s
            if not math.isfinite(nxt):
                nxt = target
            self._cur[k] = clamp(nxt, 0.0, 1.0)

        for name, v1, in zip(_HEAD_KEYS, (yaw1, pitch1, roll1)):
            vel = self._vel.get(name, 0.0)
            target = clamp(v1 + vel * gain, -lim, lim)
            cur = self._cur.get(name, 0.0)
            nxt = cur + (target - cur) * alpha_s
            if not math.isfinite(nxt):
                nxt = target
            self._cur[name] = clamp(nxt, -lim, lim)

        return self._output_dict(True)
