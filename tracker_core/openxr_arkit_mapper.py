"""OpenXR 68 (`XR_ANDROID_face_tracking`, google/GNM 명명) <-> ARKit 52 양방향 매퍼.

* `OPENXR_68`: OpenXR enum 순서 그대로의 68개 이름 (소문자, 예: `dimpler_l`,
  `eyes_closed_l`, `lip_corner_puller_l`, `tongue_out`).
* `ARKIT_52`: MediaPipe Face Landmarker가 주는 ARKit 52개 이름(`_neutral` 제외).
* 모든 매핑은 가중치 합산 후 `0.0~1.0`으로 클램프하며, 누락된 키는 0.0으로
  안전 처리한다.
"""

from __future__ import annotations

from typing import Dict, Mapping, Tuple

# ARKit 52 (MediaPipe blendshape category names minus `_neutral`)
ARKIT_52: Tuple[str, ...] = (
    "browDownLeft",
    "browDownRight",
    "browInnerUp",
    "browOuterUpLeft",
    "browOuterUpRight",
    "cheekPuff",
    "cheekSquintLeft",
    "cheekSquintRight",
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
    "jawForward",
    "jawLeft",
    "jawOpen",
    "jawRight",
    "mouthClose",
    "mouthDimpleLeft",
    "mouthDimpleRight",
    "mouthFrownLeft",
    "mouthFrownRight",
    "mouthFunnel",
    "mouthLeft",
    "mouthLowerDownLeft",
    "mouthLowerDownRight",
    "mouthPressLeft",
    "mouthPressRight",
    "mouthPucker",
    "mouthRight",
    "mouthRollLower",
    "mouthRollUpper",
    "mouthShrugLower",
    "mouthShrugUpper",
    "mouthSmileLeft",
    "mouthSmileRight",
    "mouthStretchLeft",
    "mouthStretchRight",
    "mouthUpperUpLeft",
    "mouthUpperUpRight",
    "noseSneerLeft",
    "noseSneerRight",
    "tongueOut",
)

# OpenXR XR_ANDROID_face_tracking 68 (XrFaceParameterIndicesANDROID order, lower-case)
OPENXR_68: Tuple[str, ...] = (
    "brow_lowerer_l",
    "brow_lowerer_r",
    "cheek_puff_l",
    "cheek_puff_r",
    "cheek_raiser_l",
    "cheek_raiser_r",
    "cheek_suck_l",
    "cheek_suck_r",
    "chin_raiser_b",
    "chin_raiser_t",
    "dimpler_l",
    "dimpler_r",
    "eyes_closed_l",
    "eyes_closed_r",
    "eyes_look_down_l",
    "eyes_look_down_r",
    "eyes_look_left_l",
    "eyes_look_left_r",
    "eyes_look_right_l",
    "eyes_look_right_r",
    "eyes_look_up_l",
    "eyes_look_up_r",
    "inner_brow_raiser_l",
    "inner_brow_raiser_r",
    "jaw_drop",
    "jaw_sideways_left",
    "jaw_sideways_right",
    "jaw_thrust",
    "lid_tightener_l",
    "lid_tightener_r",
    "lip_corner_depressor_l",
    "lip_corner_depressor_r",
    "lip_corner_puller_l",
    "lip_corner_puller_r",
    "lip_funneler_lb",
    "lip_funneler_lt",
    "lip_funneler_rb",
    "lip_funneler_rt",
    "lip_pressor_l",
    "lip_pressor_r",
    "lip_pucker_l",
    "lip_pucker_r",
    "lip_stretcher_l",
    "lip_stretcher_r",
    "lip_suck_lb",
    "lip_suck_lt",
    "lip_suck_rb",
    "lip_suck_rt",
    "lip_tightener_l",
    "lip_tightener_r",
    "lips_toward",
    "lower_lip_depressor_l",
    "lower_lip_depressor_r",
    "mouth_left",
    "mouth_right",
    "nose_wrinkler_l",
    "nose_wrinkler_r",
    "outer_brow_raiser_l",
    "outer_brow_raiser_r",
    "upper_lid_raiser_l",
    "upper_lid_raiser_r",
    "upper_lip_raiser_l",
    "upper_lip_raiser_r",
    "tongue_out",
    "tongue_left",
    "tongue_right",
    "tongue_up",
    "tongue_down",
)

# ---------------------------------------------------------------------------
# OpenXR -> ARKit  (source: OpenXR 68, output: ARKit 52)
# Each entry: openxr name -> ((arkit name, weight), ...)
# ---------------------------------------------------------------------------
OPENXR_TO_ARKIT: Dict[str, Tuple[Tuple[str, float], ...]] = {
    # brows
    "brow_lowerer_l": (("browDownLeft", 1.0),),
    "brow_lowerer_r": (("browDownRight", 1.0),),
    "inner_brow_raiser_l": (("browInnerUp", 0.5),),
    "inner_brow_raiser_r": (("browInnerUp", 0.5),),
    "outer_brow_raiser_l": (("browOuterUpLeft", 1.0),),
    "outer_brow_raiser_r": (("browOuterUpRight", 1.0),),
    # eyes
    "eyes_closed_l": (("eyeBlinkLeft", 1.0),),
    "eyes_closed_r": (("eyeBlinkRight", 1.0),),
    "eyes_look_down_l": (("eyeLookDownLeft", 1.0),),
    "eyes_look_down_r": (("eyeLookDownRight", 1.0),),
    "eyes_look_left_l": (("eyeLookOutLeft", 1.0),),
    "eyes_look_left_r": (("eyeLookInRight", 1.0),),
    "eyes_look_right_l": (("eyeLookInLeft", 1.0),),
    "eyes_look_right_r": (("eyeLookOutRight", 1.0),),
    "eyes_look_up_l": (("eyeLookUpLeft", 1.0),),
    "eyes_look_up_r": (("eyeLookUpRight", 1.0),),
    "lid_tightener_l": (("eyeSquintLeft", 1.0),),
    "lid_tightener_r": (("eyeSquintRight", 1.0),),
    "upper_lid_raiser_l": (("eyeWideLeft", 1.0),),
    "upper_lid_raiser_r": (("eyeWideRight", 1.0),),
    # cheeks / nose
    "cheek_puff_l": (("cheekPuff", 0.5),),
    "cheek_puff_r": (("cheekPuff", 0.5),),
    "cheek_raiser_l": (("cheekSquintLeft", 1.0),),
    "cheek_raiser_r": (("cheekSquintRight", 1.0),),
    "nose_wrinkler_l": (("noseSneerLeft", 1.0),),
    "nose_wrinkler_r": (("noseSneerRight", 1.0),),
    # jaw
    "jaw_drop": (("jawOpen", 1.0),),
    "jaw_sideways_left": (("jawLeft", 1.0),),
    "jaw_sideways_right": (("jawRight", 1.0),),
    "jaw_thrust": (("jawForward", 1.0),),
    # mouth / lips
    "lip_corner_depressor_l": (("mouthFrownLeft", 1.0),),
    "lip_corner_depressor_r": (("mouthFrownRight", 1.0),),
    "lip_corner_puller_l": (("mouthSmileLeft", 1.0),),
    "lip_corner_puller_r": (("mouthSmileRight", 1.0),),
    "dimpler_l": (("mouthDimpleLeft", 1.0),),
    "dimpler_r": (("mouthDimpleRight", 1.0),),
    "lip_funneler_lb": (("mouthFunnel", 0.25),),
    "lip_funneler_lt": (("mouthFunnel", 0.25),),
    "lip_funneler_rb": (("mouthFunnel", 0.25),),
    "lip_funneler_rt": (("mouthFunnel", 0.25),),
    "lip_pressor_l": (("mouthPressLeft", 1.0),),
    "lip_pressor_r": (("mouthPressRight", 1.0),),
    "lip_pucker_l": (("mouthPucker", 0.5),),
    "lip_pucker_r": (("mouthPucker", 0.5),),
    "lip_stretcher_l": (("mouthStretchLeft", 1.0),),
    "lip_stretcher_r": (("mouthStretchRight", 1.0),),
    "lip_suck_lb": (("mouthRollLower", 1.0),),
    "lip_suck_lt": (("mouthRollUpper", 1.0),),
    "lips_toward": (("mouthClose", 1.0),),
    "lower_lip_depressor_l": (("mouthLowerDownLeft", 1.0),),
    "lower_lip_depressor_r": (("mouthLowerDownRight", 1.0),),
    "upper_lip_raiser_l": (("mouthUpperUpLeft", 1.0),),
    "upper_lip_raiser_r": (("mouthUpperUpRight", 1.0),),
    "chin_raiser_b": (("mouthShrugLower", 1.0),),
    "chin_raiser_t": (("mouthShrugUpper", 1.0),),
    "mouth_left": (("mouthLeft", 1.0),),
    "mouth_right": (("mouthRight", 1.0),),
    "tongue_out": (("tongueOut", 1.0),),
    # OpenXR 전용(ARKit 대응 없음) — 값은 무시된다:
    # cheek_suck_l/r, lip_suck_rb/rt, lip_tightener_l/r, tongue_left/right/up/down
}

# ---------------------------------------------------------------------------
# ARKit -> OpenXR  (source: ARKit 52, output: OpenXR 68)
# ---------------------------------------------------------------------------
ARKIT_TO_OPENXR: Dict[str, Tuple[Tuple[str, float], ...]] = {
    "browDownLeft": (("brow_lowerer_l", 1.0),),
    "browDownRight": (("brow_lowerer_r", 1.0),),
    "browInnerUp": (("inner_brow_raiser_l", 1.0), ("inner_brow_raiser_r", 1.0)),
    "browOuterUpLeft": (("outer_brow_raiser_l", 1.0),),
    "browOuterUpRight": (("outer_brow_raiser_r", 1.0),),
    "cheekPuff": (("cheek_puff_l", 1.0), ("cheek_puff_r", 1.0)),
    "cheekSquintLeft": (("cheek_raiser_l", 1.0),),
    "cheekSquintRight": (("cheek_raiser_r", 1.0),),
    "eyeBlinkLeft": (("eyes_closed_l", 1.0),),
    "eyeBlinkRight": (("eyes_closed_r", 1.0),),
    "eyeLookDownLeft": (("eyes_look_down_l", 1.0),),
    "eyeLookDownRight": (("eyes_look_down_r", 1.0),),
    "eyeLookInLeft": (("eyes_look_right_l", 1.0),),
    "eyeLookInRight": (("eyes_look_left_r", 1.0),),
    "eyeLookOutLeft": (("eyes_look_left_l", 1.0),),
    "eyeLookOutRight": (("eyes_look_right_r", 1.0),),
    "eyeLookUpLeft": (("eyes_look_up_l", 1.0),),
    "eyeLookUpRight": (("eyes_look_up_r", 1.0),),
    "eyeSquintLeft": (("lid_tightener_l", 1.0),),
    "eyeSquintRight": (("lid_tightener_r", 1.0),),
    "eyeWideLeft": (("upper_lid_raiser_l", 1.0),),
    "eyeWideRight": (("upper_lid_raiser_r", 1.0),),
    "jawForward": (("jaw_thrust", 1.0),),
    "jawLeft": (("jaw_sideways_left", 1.0),),
    "jawOpen": (("jaw_drop", 1.0),),
    "jawRight": (("jaw_sideways_right", 1.0),),
    "mouthClose": (("lips_toward", 1.0),),
    "mouthDimpleLeft": (("dimpler_l", 1.0),),
    "mouthDimpleRight": (("dimpler_r", 1.0),),
    "mouthFrownLeft": (("lip_corner_depressor_l", 1.0),),
    "mouthFrownRight": (("lip_corner_depressor_r", 1.0),),
    "mouthFunnel": (
        ("lip_funneler_lt", 1.0),
        ("lip_funneler_lb", 1.0),
        ("lip_funneler_rt", 1.0),
        ("lip_funneler_rb", 1.0),
    ),
    "mouthLeft": (("mouth_left", 1.0),),
    "mouthLowerDownLeft": (("lower_lip_depressor_l", 1.0),),
    "mouthLowerDownRight": (("lower_lip_depressor_r", 1.0),),
    "mouthPressLeft": (("lip_pressor_l", 1.0),),
    "mouthPressRight": (("lip_pressor_r", 1.0),),
    "mouthPucker": (("lip_pucker_l", 1.0), ("lip_pucker_r", 1.0)),
    "mouthRight": (("mouth_right", 1.0),),
    "mouthRollLower": (("lip_suck_lb", 1.0),),
    "mouthRollUpper": (("lip_suck_lt", 1.0),),
    "mouthShrugLower": (("chin_raiser_b", 1.0),),
    "mouthShrugUpper": (("chin_raiser_t", 1.0),),
    "mouthSmileLeft": (("lip_corner_puller_l", 1.0),),
    "mouthSmileRight": (("lip_corner_puller_r", 1.0),),
    "mouthStretchLeft": (("lip_stretcher_l", 1.0),),
    "mouthStretchRight": (("lip_stretcher_r", 1.0),),
    "mouthUpperUpLeft": (("upper_lip_raiser_l", 1.0),),
    "mouthUpperUpRight": (("upper_lip_raiser_r", 1.0),),
    "noseSneerLeft": (("nose_wrinkler_l", 1.0),),
    "noseSneerRight": (("nose_wrinkler_r", 1.0),),
    "tongueOut": (("tongue_out", 1.0),),
}

ARKIT_SET = frozenset(ARKIT_52)
OPENXR_SET = frozenset(OPENXR_68)

# OpenXR 채널 중 ARKit 52만으로는 만들 수 없는 채널(항상 0.0)
OPENXR_ONLY: Tuple[str, ...] = tuple(
    n for n in OPENXR_68 if n not in {o for lst in ARKIT_TO_OPENXR.values() for o, _ in lst}
)


def _clamp01(v: float) -> float:
    if v != v:  # NaN
        return 0.0
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else v


def _num(v: object) -> float:
    try:
        f = float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0
    if f != f or f in (float("inf"), float("-inf")):
        return 0.0
    return f


def _apply_table(
    values: Mapping[str, float],
    table: Mapping[str, Tuple[Tuple[str, float], ...]],
    targets: Tuple[str, ...],
) -> Dict[str, float]:
    out: Dict[str, float] = {t: 0.0 for t in targets}
    if not values:
        return out
    for src, dsts in table.items():
        raw = values.get(src)
        if raw is None:
            continue
        v = _clamp01(_num(raw))
        if v <= 0.0:
            continue
        for dst, weight in dsts:
            out[dst] = out.get(dst, 0.0) + v * weight
    for k in out:
        out[k] = _clamp01(out[k])
    return out


def openxr_to_arkit(values: Mapping[str, float]) -> Dict[str, float]:
    """OpenXR 68 입력 -> ARKit 52 출력 (누락 키는 0.0)."""
    return _apply_table(values, OPENXR_TO_ARKIT, ARKIT_52)


def arkit_to_openxr(values: Mapping[str, float]) -> Dict[str, float]:
    """ARKit 52 입력 -> OpenXR 68 출력 (누락 키·매핑 없는 채널은 0.0)."""
    return _apply_table(values, ARKIT_TO_OPENXR, OPENXR_68)


def convert(
    values: Mapping[str, float], source: str, target: str
) -> Dict[str, float]:
    """source/target: 'arkit' | 'openxr'."""
    src = source.lower()
    dst = target.lower()
    if src == dst:
        names = ARKIT_52 if dst == "arkit" else OPENXR_68
        return {n: _clamp01(_num(values.get(n, 0.0))) for n in names}
    if src == "openxr" and dst == "arkit":
        return openxr_to_arkit(values)
    if src == "arkit" and dst == "openxr":
        return arkit_to_openxr(values)
    raise ValueError(f"unknown source/target: {source!r} -> {target!r}")


def validate_tables() -> None:
    """매핑 테이블 정합성 검사 (테스트/자체 점검용)."""
    for src, dsts in OPENXR_TO_ARKIT.items():
        if src not in OPENXR_SET:
            raise ValueError(f"OPENXR_TO_ARKIT: unknown source {src!r}")
        for dst, w in dsts:
            if dst not in ARKIT_SET:
                raise ValueError(f"OPENXR_TO_ARKIT: unknown target {dst!r}")
            if not (0.0 < float(w) <= 1.0):
                raise ValueError(f"OPENXR_TO_ARKIT: bad weight {w!r} for {dst!r}")
    for src, dsts in ARKIT_TO_OPENXR.items():
        if src not in ARKIT_SET:
            raise ValueError(f"ARKIT_TO_OPENXR: unknown source {src!r}")
        for dst, w in dsts:
            if dst not in OPENXR_SET:
                raise ValueError(f"ARKIT_TO_OPENXR: unknown target {dst!r}")
            if not (0.0 < float(w) <= 1.0):
                raise ValueError(f"ARKIT_TO_OPENXR: bad weight {w!r} for {dst!r}")
    if len(ARKIT_52) != 52 or len(set(ARKIT_52)) != 52:
        raise ValueError("ARKIT_52 must contain 52 unique names")
    if len(OPENXR_68) != 68 or len(set(OPENXR_68)) != 68:
        raise ValueError("OPENXR_68 must contain 68 unique names")
    # Every ARKit shape must be reachable from OpenXR and vice versa (for mapped set)
    missing_arkit = [a for a in ARKIT_52 if a not in {d for ds in OPENXR_TO_ARKIT.values() for d, _ in ds}]
    if missing_arkit:
        raise ValueError(f"ARKit shapes without OpenXR source: {missing_arkit}")
    missing_openxr = [
        o
        for o in OPENXR_68
        if o not in OPENXR_ONLY and o not in {d for ds in ARKIT_TO_OPENXR.values() for d, _ in ds}
    ]
    if missing_openxr:
        raise ValueError(f"OpenXR shapes without ARKit source: {missing_openxr}")
