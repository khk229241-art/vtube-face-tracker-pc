"""One-Euro Filter (Casiez, Roussel, Vogel 2012) — 방송용 표준 저지연 스무딩.

* 스칼라(`OneEuroFilter`)와 dict 벡터(`OneEuroFilterVec`)를 제공한다.
* `min_cutoff`(느린 움직임 떨림 억제), `beta`(빠른 움직임 반응성),
  `d_cutoff`(미분 신호 저역통과)를 실시간으로 조절할 수 있다.
* `NaN`/`Inf` 입력, `dt<=0`, 과도한 `dt`(긴 공백)도 예외 없이 안전 처리한다.
"""

from __future__ import annotations

import math
from typing import Dict, Mapping, Optional

DEFAULT_MIN_DT = 1e-4
DEFAULT_MAX_DT = 0.25
DEFAULT_FALLBACK_DT = 1.0 / 60.0


def is_finite(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def smoothing_factor(cutoff: float, dt: float) -> float:
    """alpha for a first-order low-pass with the given cutoff (Hz) and dt (s)."""
    if not is_finite(cutoff) or cutoff <= 0.0:
        return 1.0
    r = 2.0 * math.pi * cutoff * dt
    if r <= 0.0:
        return 0.0
    return r / (r + 1.0)


class _LowPass:
    __slots__ = ("value", "initialized")

    def __init__(self) -> None:
        self.value = 0.0
        self.initialized = False

    def reset(self) -> None:
        self.value = 0.0
        self.initialized = False

    def filter(self, x: float, alpha: float) -> float:
        if not self.initialized:
            self.value = x
            self.initialized = True
        else:
            a = alpha if is_finite(alpha) else 1.0
            a = 0.0 if a < 0.0 else 1.0 if a > 1.0 else a
            self.value = a * x + (1.0 - a) * self.value
        return self.value


class OneEuroFilter:
    """Scalar One-Euro filter with defensive guards."""

    def __init__(
        self,
        min_cutoff: float = 1.0,
        beta: float = 0.0,
        d_cutoff: float = 1.0,
        min_dt: float = DEFAULT_MIN_DT,
        max_dt: float = DEFAULT_MAX_DT,
        fallback_dt: float = DEFAULT_FALLBACK_DT,
    ) -> None:
        self.min_cutoff = float(min_cutoff)
        self.beta = float(beta)
        self.d_cutoff = float(d_cutoff)
        self.min_dt = float(min_dt)
        self.max_dt = float(max_dt)
        self.fallback_dt = float(fallback_dt)
        self._x = _LowPass()
        self._dx = _LowPass()
        self._prev_raw: Optional[float] = None
        self._last_output = 0.0
        self._has_output = False
        self._last_valid_dt = self.fallback_dt

    # -- configuration ---------------------------------------------------
    def configure(
        self,
        min_cutoff: Optional[float] = None,
        beta: Optional[float] = None,
        d_cutoff: Optional[float] = None,
    ) -> None:
        if min_cutoff is not None and is_finite(min_cutoff) and min_cutoff > 0:
            self.min_cutoff = float(min_cutoff)
        if beta is not None and is_finite(beta) and beta >= 0:
            self.beta = float(beta)
        if d_cutoff is not None and is_finite(d_cutoff) and d_cutoff > 0:
            self.d_cutoff = float(d_cutoff)

    def reset(self) -> None:
        self._x.reset()
        self._dx.reset()
        self._prev_raw = None
        self._last_output = 0.0
        self._has_output = False
        self._last_valid_dt = self.fallback_dt

    @property
    def value(self) -> float:
        """Last filtered output (0.0 before the first valid sample)."""
        return self._last_output if self._has_output else 0.0

    # -- core ------------------------------------------------------------
    def _sanitize_dt(self, dt: Optional[float]) -> float:
        if dt is None or not is_finite(dt) or dt <= 0.0:
            dt = self._last_valid_dt if self._last_valid_dt > 0 else self.fallback_dt
        dt = min(max(float(dt), self.min_dt), self.max_dt)
        self._last_valid_dt = dt
        return dt

    def __call__(self, value: float, dt: Optional[float] = None) -> float:
        # NaN / Inf / non-numeric: keep the last good output, never corrupt state.
        if not is_finite(value):
            return self._last_output if self._has_output else 0.0
        x = float(value)
        dt_s = self._sanitize_dt(dt)

        if self._prev_raw is None:
            derivative = 0.0
        else:
            derivative = (x - self._prev_raw) / dt_s
        self._prev_raw = x

        edx = self._dx.filter(derivative, smoothing_factor(self.d_cutoff, dt_s))
        cutoff = self.min_cutoff + self.beta * abs(edx)
        if not is_finite(cutoff) or cutoff <= 0.0:
            cutoff = max(self.min_cutoff, 1e-3)
        out = self._x.filter(x, smoothing_factor(cutoff, dt_s))
        if not is_finite(out):
            out = self._last_output if self._has_output else x
        self._last_output = out
        self._has_output = True
        return out


class OneEuroFilterVec:
    """Vector One-Euro filter over a dict of named channels."""

    def __init__(
        self,
        min_cutoff: float = 1.0,
        beta: float = 0.0,
        d_cutoff: float = 1.0,
        **kwargs,
    ) -> None:
        self._kwargs = kwargs
        self._filters: Dict[str, OneEuroFilter] = {}
        self._params = (float(min_cutoff), float(beta), float(d_cutoff))

    @property
    def params(self):
        return self._params

    def configure(
        self,
        min_cutoff: Optional[float] = None,
        beta: Optional[float] = None,
        d_cutoff: Optional[float] = None,
    ) -> None:
        mc, b, dc = self._params
        if min_cutoff is not None and is_finite(min_cutoff) and min_cutoff > 0:
            mc = float(min_cutoff)
        if beta is not None and is_finite(beta) and beta >= 0:
            b = float(beta)
        if d_cutoff is not None and is_finite(d_cutoff) and d_cutoff > 0:
            dc = float(d_cutoff)
        self._params = (mc, b, dc)
        for f in self._filters.values():
            f.configure(min_cutoff=mc, beta=b, d_cutoff=dc)

    def channel(self, name: str) -> OneEuroFilter:
        f = self._filters.get(name)
        if f is None:
            mc, b, dc = self._params
            f = OneEuroFilter(min_cutoff=mc, beta=b, d_cutoff=dc, **self._kwargs)
            self._filters[name] = f
        return f

    def prune(self, keep: Optional[set] = None) -> None:
        """Drop filters for channels no longer active (keeps CPU/memory small)."""
        if keep is None:
            self._filters.clear()
            return
        for k in list(self._filters.keys()):
            if k not in keep:
                del self._filters[k]

    def reset(self) -> None:
        for f in self._filters.values():
            f.reset()

    def __call__(self, values: Mapping[str, float], dt: Optional[float] = None) -> Dict[str, float]:
        out: Dict[str, float] = {}
        for name, value in values.items():
            out[name] = self.channel(name)(value, dt)
        return out
