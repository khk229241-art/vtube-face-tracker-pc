"""경량 9감정 자동 판별 엔진 (순수 Python, 고속).

입력: 블렌드셰이프 dict (ARKit 52 — 누락 키는 0.0)
출력: 9가지 세부 감정 (`neutral`, `happy`, `sad`, `angry`, `surprised`,
      `shy`, `sleepy`, `wink_left`, `wink_right`) 의 점수(0~1) + 안정화된 현재 감정.

안정화
------
* **히스테리시스**: 새 감정으로 넘어가려면 `threshold + hysteresis` 이상,
  현재 감정이 식어야 할 때는 `threshold - hysteresis` 미만이어야 한다.
* **최소 유지 시간(sustain)**: 후보 감정이 `min_hold_ms`(기본 140ms) 연속으로
  최고점이어야 전환한다 → 100ms 안팎의 순간 깜빡임이 `wink_*`/`sleepy`로
  오탐되지 않는다.
* 단, `neutral` 복귀는 위 조건이 사라지면(후보 점수가 식으면) 빠르게 돌아온다.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Mapping, Optional, Tuple

EMOTIONS: Tuple[str, ...] = (
    "neutral",
    "happy",
    "sad",
    "angry",
    "surprised",
    "shy",
    "sleepy",
    "wink_left",
    "wink_right",
)
EMOTION_INDEX: Dict[str, int] = {name: i for i, name in enumerate(EMOTIONS)}

# VMC `/VMC/Ext/Blend/Val` 로 내보낼 VRM 프리셋 블렌드셰이프 이름 (감정 -> 이름들)
EMOTION_TO_VMC: Dict[str, Tuple[str, ...]] = {
    "neutral": ("Neutral",),
    "happy": ("Joy",),
    "sad": ("Sorrow",),
    "angry": ("Angry",),
    "surprised": ("Surprised",),
    "shy": ("Fun",),
    "sleepy": (),
    "wink_left": ("Blink_L",),
    "wink_right": ("Blink_R",),
}

# VMC 로 내보내는 전체 VRM 프리셋 이름(매 프레임 0으로 리셋 가능하도록 전체 목록 유지)
VMC_EMOTION_BLEND_NAMES: Tuple[str, ...] = ("Neutral", "Joy", "Sorrow", "Angry", "Fun", "Surprised", "Blink_L", "Blink_R")

EMOTION_LABELS_KO: Dict[str, str] = {
    "neutral": "무표정",
    "happy": "기쁨",
    "sad": "슬픔",
    "angry": "화남",
    "surprised": "놀람",
    "shy": "수줍음",
    "sleepy": "졸림",
    "wink_left": "왼눈 윙크",
    "wink_right": "오른눈 윙크",
}

SPRITE_KEYS_12: Tuple[str, ...] = (
    "idle_open",
    "blink_closed",
    "talk_open",
    "blink_talk",
    "happy",
    "sad",
    "angry",
    "surprised",
    "shy",
    "sleepy",
    "wink_left",
    "wink_right",
)

# VRM 0.x / 1.0 프리셋 이름 (소문자 비교용)
VRM0_EMOTION_PRESETS = ("joy", "angry", "sorrow", "fun")
VRM1_EMOTION_PRESETS = ("happy", "angry", "sad", "relaxed", "surprised")


def _f(blends: Mapping[str, float], name: str) -> float:
    try:
        v = float(blends.get(name, 0.0))
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(v):
        return 0.0
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else v


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else v


@dataclass
class EmotionResult:
    emotion: str = "neutral"
    emotion_id: int = 0
    score: float = 0.0
    scores: Dict[str, float] = field(default_factory=dict)
    changed: bool = False
    sprite_key: str = "idle_open"


class EmotionEngine:
    def __init__(
        self,
        threshold: float = 0.45,
        hysteresis: float = 0.08,
        min_hold_ms: float = 140.0,
        talk_threshold: float = 0.25,
    ) -> None:
        self.threshold = float(threshold)
        self.hysteresis = float(hysteresis)
        self.min_hold_ms = float(min_hold_ms)
        self.talk_threshold = float(talk_threshold)
        self.current: str = "neutral"
        self.current_score: float = 0.0
        self._pending: Optional[str] = None
        self._pending_since: float = 0.0
        self._last_time: Optional[float] = None
        self._last_result: EmotionResult = EmotionResult()

    # ------------------------------------------------------------------
    def reset(self) -> None:
        self.current = "neutral"
        self.current_score = 0.0
        self._pending = None
        self._pending_since = 0.0
        self._last_time = None
        self._last_result = EmotionResult()

    # ------------------------------------------------------------------
    @staticmethod
    def compute_scores(blends: Mapping[str, float]) -> Dict[str, float]:
        """블렌드셰이프 → 9감정 점수(0~1). 순수 함수(테스트/디버깅 용이)."""
        blink_l = _f(blends, "eyeBlinkLeft")
        blink_r = _f(blends, "eyeBlinkRight")
        squint = 0.5 * (_f(blends, "eyeSquintLeft") + _f(blends, "eyeSquintRight"))
        wide = 0.5 * (_f(blends, "eyeWideLeft") + _f(blends, "eyeWideRight"))
        smile = 0.5 * (_f(blends, "mouthSmileLeft") + _f(blends, "mouthSmileRight"))
        frown = 0.5 * (_f(blends, "mouthFrownLeft") + _f(blends, "mouthFrownRight"))
        brow_down = 0.5 * (_f(blends, "browDownLeft") + _f(blends, "browDownRight"))
        brow_inner = _f(blends, "browInnerUp")
        brow_outer = 0.5 * (_f(blends, "browOuterUpLeft") + _f(blends, "browOuterUpRight"))
        brow_up = max(brow_inner, brow_outer)
        jaw = _f(blends, "jawOpen")
        cheek = 0.5 * (_f(blends, "cheekSquintLeft") + _f(blends, "cheekSquintRight"))
        sneer = 0.5 * (_f(blends, "noseSneerLeft") + _f(blends, "noseSneerRight"))
        pucker = _f(blends, "mouthPucker")
        funnel = _f(blends, "mouthFunnel")
        shrug_upper = _f(blends, "mouthShrugUpper")
        dimple = 0.5 * (_f(blends, "mouthDimpleLeft") + _f(blends, "mouthDimpleRight"))
        stretch = 0.5 * (_f(blends, "mouthStretchLeft") + _f(blends, "mouthStretchRight"))
        both_closed = min(blink_l, blink_r)

        happy = _clamp01(0.80 * smile + 0.25 * cheek + 0.15 * dimple - 0.70 * frown - 0.45 * brow_down - 0.30 * pucker)
        sad = _clamp01(0.85 * frown + 0.30 * max(0.0, brow_inner - brow_down) + 0.20 * _f(blends, "mouthShrugLower") + 0.15 * _f(blends, "mouthRollLower") - 0.60 * smile - 0.30 * jaw)
        angry = _clamp01(0.90 * brow_down + 0.40 * sneer + 0.30 * stretch + 0.15 * squint - 0.50 * smile - 0.35 * wide - 0.25 * brow_inner)
        surprised = _clamp01(0.55 * wide + 0.50 * brow_up + 0.45 * jaw + 0.15 * shrug_upper - 0.55 * smile - 0.45 * brow_down - 0.35 * squint)
        shy = _clamp01(0.45 * pucker + 0.45 * squint + 0.35 * smile + 0.25 * cheek + 0.20 * funnel + 0.25 * blush_proxy(blends) - 0.45 * jaw - 0.30 * wide - 0.35 * brow_down)
        sleepy = _clamp01(0.90 * squint + 0.40 * both_closed + 0.25 * _f(blends, "mouthShrugLower") + 0.20 * _f(blends, "mouthRollLower") - 0.60 * wide - 0.45 * smile - 0.35 * brow_up - 0.30 * jaw)
        wink_left = _clamp01(0.95 * blink_l * (1.0 - blink_r) + 0.15 * smile * blink_l * (1.0 - blink_r) - 0.35 * squint)
        wink_right = _clamp01(0.95 * blink_r * (1.0 - blink_l) + 0.15 * smile * blink_r * (1.0 - blink_l) - 0.35 * squint)

        cand = {
            "happy": happy,
            "sad": sad,
            "angry": angry,
            "surprised": surprised,
            "shy": shy,
            "sleepy": sleepy,
            "wink_left": wink_left,
            "wink_right": wink_right,
        }
        best = max(cand.values()) if cand else 0.0
        neutral = _clamp01(1.0 - 0.95 * best)
        scores = {"neutral": neutral}
        scores.update(cand)
        return scores

    # ------------------------------------------------------------------
    def update(
        self,
        blends: Mapping[str, float],
        now_s: float,
        face_found: bool = True,
        talk_active: Optional[bool] = None,
    ) -> EmotionResult:
        try:
            now = float(now_s)
            if not math.isfinite(now):
                now = self._last_time if self._last_time is not None else 0.0
        except (TypeError, ValueError):
            now = self._last_time if self._last_time is not None else 0.0
        if self._last_time is not None and now < self._last_time:
            now = self._last_time
        dt_since = 0.0 if self._last_time is None else now - self._last_time
        self._last_time = now

        if not face_found or not blends:
            scores = {name: (1.0 if name == "neutral" else 0.0) for name in EMOTIONS}
            self._pending = None
            changed = self.current != "neutral"
            self.current = "neutral"
            self.current_score = 1.0
            res = EmotionResult(
                emotion="neutral", emotion_id=0, score=1.0, scores=scores, changed=changed, sprite_key="idle_open"
            )
            self._last_result = res
            return res

        scores = self.compute_scores(blends)
        candidates = {k: v for k, v in scores.items() if k != "neutral"}
        top_name, top_score = max(candidates.items(), key=lambda kv: kv[1])
        enter = self.threshold + (self.hysteresis if self.current != top_name else 0.0)
        # 현재 감정이 top 이 아닐 때: 히스테리시스 여유를 요구
        want = top_name if top_score >= enter else "neutral"

        if want == self.current:
            self._pending = None
            self.current_score = float(scores.get(self.current, 0.0)) if self.current != "neutral" else float(scores["neutral"])
        else:
            # 빠른 복귀: neutral 로 돌아갈 때는 후보 점수가 기준 아래로 내려가면 즉시
            if want == "neutral":
                # 현재 감정이 아직 threshold-hysteresis 이상이면 유지(채터링 방지)
                cur_score = float(scores.get(self.current, 0.0))
                if self.current != "neutral" and cur_score >= max(0.0, self.threshold - self.hysteresis):
                    want = self.current
            if want != self.current:
                min_hold_s = self.min_hold_ms / 1000.0
                if self._pending == want:
                    sustained = (now - self._pending_since) >= min_hold_s
                else:
                    self._pending = want
                    self._pending_since = now
                    sustained = False
                # neutral 복귀는 sustain 없이도 허용(단, 최소 1틱 경과 후)
                if want == "neutral" and dt_since >= 0.0:
                    sustained = True
                if sustained:
                    self.current = want
                    self._pending = None

        emotion = self.current
        score = float(scores.get(emotion, 0.0))
        self.current_score = score

        jaw = _f(blends, "jawOpen")
        both_closed = min(_f(blends, "eyeBlinkLeft"), _f(blends, "eyeBlinkRight")) >= 0.6
        talking = (jaw >= self.talk_threshold) if talk_active is None else bool(talk_active)
        sprite = self.sprite_key_for(emotion, talking=talking, both_closed=both_closed)

        res = EmotionResult(
            emotion=emotion,
            emotion_id=EMOTION_INDEX[emotion],
            score=score,
            scores=scores,
            changed=emotion != self._last_result.emotion,
            sprite_key=sprite,
        )
        self._last_result = res
        return res

    @staticmethod
    def sprite_key_for(emotion: str, talking: bool = False, both_closed: bool = False) -> str:
        """현재 감정 → PNGTuber 12종 팩 스프라이트 키."""
        if emotion == "neutral":
            if talking and both_closed:
                return "blink_talk"
            if talking:
                return "talk_open"
            if both_closed:
                return "blink_closed"
            return "idle_open"
        if emotion in SPRITE_KEYS_12:
            return emotion
        return "idle_open"

    # ------------------------------------------------------------------
    # 출력 매핑
    # ------------------------------------------------------------------
    @staticmethod
    def vmc_emotion_values(emotion: str, score: float) -> Dict[str, float]:
        """VMC `/VMC/Ext/Blend/Val` 에 섞어 보낼 VRM 프리셋 값 (전체 이름 0 초기화 포함)."""
        out: Dict[str, float] = {n: 0.0 for n in VMC_EMOTION_BLEND_NAMES}
        for name in EMOTION_TO_VMC.get(emotion, ()):
            if name in out:
                out[name] = _clamp01(float(score))
        return out

    @staticmethod
    def vrchat_emotion_id(emotion: str) -> int:
        return EMOTION_INDEX.get(emotion, 0)


def blush_proxy(blends: Mapping[str, float]) -> float:
    """ARKit 52에는 홍조 블렌드셰이프가 없으므로 볼 긴장/미소로 근사한다."""
    cheek = 0.5 * (_f(blends, "cheekSquintLeft") + _f(blends, "cheekSquintRight"))
    smile = 0.5 * (_f(blends, "mouthSmileLeft") + _f(blends, "mouthSmileRight"))
    return min(cheek, smile)
