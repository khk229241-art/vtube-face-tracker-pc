"""프레임 처리 파이프라인: 엔진 → One-Euro → 캘리브레이션 → 기능/티어 필터 →
보간(60Hz) → 델타 게이트 → VMC / VRChat OSC / JSON / VTube Studio 송출.

GUI(app.py)와 헤드리스 자체 테스트가 같은 파이프라인을 사용한다.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Deque, Dict, List, Optional, Tuple

from . import performance as perf
from .calibrator import Calibrator
from .config import TrackerSettings
from .emotion_engine import EmotionEngine
from .frame_interpolator import FrameInterpolator, InterpOutput
from .one_euro_filter import OneEuroFilter, OneEuroFilterVec
from .openxr_arkit_mapper import arkit_to_openxr
from .osc_vmc_sender import (
    FrameSendReport,
    JsonUdpSender,
    VmcSender,
    VrchatOscSender,
)
from .pose_math import clamp, is_finite_number, quat_from_euler, sanitize_float
from .vts_ws_client import (
    VtsSenderService,
    compute_vts_normalized,
    map_normalized_to_bounds,
)


@dataclass
class ProcessedFrame:
    t: float = 0.0
    found: bool = False
    blendshapes: Dict[str, float] = field(default_factory=dict)
    head_yaw: float = 0.0
    head_pitch: float = 0.0
    head_roll: float = 0.0
    engine_ms: float = 0.0
    total_ms: float = 0.0
    note: str = ""
    auto_downgraded_to: Optional[str] = None
    emotion: str = "neutral"
    sprite_key: str = "idle_open"


@dataclass
class TickOutput:
    t: float = 0.0
    blendshapes: Dict[str, float] = field(default_factory=dict)
    openxr: Optional[Dict[str, float]] = None
    head_yaw: float = 0.0
    head_pitch: float = 0.0
    head_roll: float = 0.0
    head_quat: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 1.0)
    face_found: bool = False
    packets_sent: int = 0
    values_sent: int = 0
    values_total: int = 0
    vmc_report: Optional[FrameSendReport] = None
    vrchat_report: Optional[FrameSendReport] = None
    emotion: str = "neutral"
    emotion_id: int = 0
    emotion_score: float = 0.0
    sprite_key: str = "idle_open"


class TrackerPipeline:
    def __init__(
        self,
        settings: TrackerSettings,
        engine,
        clock: Callable[[], float] = time.monotonic,
        senders_enabled: bool = True,
    ) -> None:
        self.settings = settings
        self.engine = engine
        self.clock = clock
        self.senders_enabled = bool(senders_enabled)
        self.on_settings_changed: Optional[Callable[[TrackerSettings, bool], None]] = None

        self.calibrator = Calibrator.from_dict(settings.calibration)
        self.blend_filter = OneEuroFilterVec(settings.smoothing_min_cutoff, settings.smoothing_beta, d_cutoff=1.0)
        self.head_filters = {
            axis: OneEuroFilter(settings.smoothing_min_cutoff, settings.smoothing_beta * 2.0, d_cutoff=1.0)
            for axis in ("yaw", "pitch", "roll")
        }
        self.interp = FrameInterpolator(
            output_hz=settings.output_hz,
            enabled=settings.enable_interpolation,
            max_extrapolate_ms=settings.max_extrapolate_ms,
            neutral_after_ms=settings.neutral_after_ms,
            neutral_blend_ms=settings.neutral_blend_ms,
            smooth_ms=settings.interp_smoothing_ms,
        )
        self.interp.set_keys(settings.active_arkit())

        self.emotion = EmotionEngine()
        self.frame_sink: Optional[Callable[[Dict[str, object]], None]] = None
        self.last_tick: Optional[TickOutput] = None

        self.autoq = perf.AutoQualityController(window=30, budget_ratio=0.85, floor_key="low")
        self.auto_downgrade_count = 0
        self.last_auto_downgrade: Optional[str] = None

        # runtime state
        self._last_frame_time: Optional[float] = None
        self._calibrating = False
        self._cal_head: List[Tuple[float, float, float]] = []
        self._cal_blend: List[Dict[str, float]] = []
        self._last_interp_face_found = False

        # senders
        self.vmc: Optional[VmcSender] = None
        self.vrchat: Optional[VrchatOscSender] = None
        self.json_udp: Optional[JsonUdpSender] = None
        self.vts: Optional[VtsSenderService] = None
        self._build_senders()

        # stats
        self.frames_processed = 0
        self.frames_found = 0
        self.frames_lost = 0
        self.engine_ms_window: Deque[float] = deque(maxlen=120)
        self.total_ms_window: Deque[float] = deque(maxlen=120)
        self.packets_sent_total = 0
        self.ticks_total = 0
        self.outputs_per_second = 0.0
        self._vts_bounds: Optional[Dict[str, Tuple[float, float]]] = None

    # ------------------------------------------------------------------
    # settings / senders
    # ------------------------------------------------------------------
    def _build_senders(self) -> None:
        self.close_senders()
        if not self.senders_enabled:
            return
        s = self.settings
        self.vmc = VmcSender(
            host=s.vmc_host,
            port=s.vmc_port,
            delta_threshold=s.delta_threshold,
            heartbeat_s=s.heartbeat_s,
        )
        self.vrchat = VrchatOscSender(
            host=s.vrchat_host,
            port=s.vrchat_port,
            prefix=s.vrchat_prefix,
            delta_threshold=s.delta_threshold,
            heartbeat_s=s.heartbeat_s,
            send_face_tracking=s.vrchat_send_face_tracking,
            head_range_deg=s.vrchat_head_range_deg,
        )
        self.json_udp = JsonUdpSender(host=s.json_udp_host, port=s.json_udp_port)

    def close_senders(self) -> None:
        for sender in (self.vmc, self.vrchat, self.json_udp):
            if sender is not None:
                try:
                    sender.close()
                except Exception:
                    pass
        self.vmc = None
        self.vrchat = None
        self.json_udp = None

    def apply_settings(self, settings: TrackerSettings, rebuild_senders: bool = False) -> None:
        """Apply changed settings live (sliders/toggles take effect immediately)."""
        self.settings = settings
        self.blend_filter.configure(min_cutoff=settings.smoothing_min_cutoff, beta=settings.smoothing_beta)
        for f in self.head_filters.values():
            f.configure(min_cutoff=settings.smoothing_min_cutoff, beta=settings.smoothing_beta * 2.0)
        self.interp.configure(
            output_hz=settings.output_hz,
            enabled=settings.enable_interpolation,
            max_extrapolate_ms=settings.max_extrapolate_ms,
            neutral_after_ms=settings.neutral_after_ms,
            neutral_blend_ms=settings.neutral_blend_ms,
            smooth_ms=settings.interp_smoothing_ms,
        )
        self.interp.set_keys(settings.active_arkit())
        self.blend_filter.prune(set(settings.active_arkit()))
        if rebuild_senders or (self.senders_enabled and (self.vmc is None or self.vrchat is None or self.json_udp is None)):
            self._build_senders()
        else:
            if self.vmc is not None:
                self.vmc.configure(
                    host=settings.vmc_host,
                    port=settings.vmc_port,
                    delta_threshold=settings.delta_threshold,
                    heartbeat_s=settings.heartbeat_s,
                )
            if self.vrchat is not None:
                self.vrchat.configure(
                    host=settings.vrchat_host,
                    port=settings.vrchat_port,
                    prefix=settings.vrchat_prefix,
                    delta_threshold=settings.delta_threshold,
                    heartbeat_s=settings.heartbeat_s,
                    send_face_tracking=settings.vrchat_send_face_tracking,
                    head_range_deg=settings.vrchat_head_range_deg,
                )
            if self.json_udp is not None:
                self.json_udp.configure(host=settings.json_udp_host, port=settings.json_udp_port)

    def _notify_settings_changed(self, preset_changed: bool = False) -> None:
        cb = self.on_settings_changed
        if cb is not None:
            try:
                cb(self.settings, preset_changed)
            except Exception:
                pass

    def apply_preset(self, key: str, auto: bool = False) -> None:
        """Apply preset recommended values (user click or auto downgrade)."""
        self.settings.apply_preset(key)
        self.autoq.clear_window()
        if not auto:
            self.auto_downgrade_count = 0
            self.last_auto_downgrade = None
        self.apply_settings(self.settings)
        self._notify_settings_changed(preset_changed=True)

    def restore_preset_defaults(self) -> None:
        """'프리셋 기본값으로 복원' — keep preset & non-preset fields (toggles/sliders)."""
        self.settings.apply_preset(self.settings.preset)
        self.apply_settings(self.settings)
        self._notify_settings_changed(preset_changed=True)

    # ------------------------------------------------------------------
    # calibration
    # ------------------------------------------------------------------
    @property
    def calibrating(self) -> bool:
        return self._calibrating

    def begin_calibration(self) -> None:
        self._calibrating = True
        self._cal_head.clear()
        self._cal_blend.clear()

    def cancel_calibration(self) -> None:
        self._calibrating = False
        self._cal_head.clear()
        self._cal_blend.clear()

    def end_calibration(self) -> bool:
        self._calibrating = False
        ok = len(self._cal_head) >= 3
        if ok:
            self.calibrator.capture_neutral(self._cal_head, self._cal_blend)
            self.settings.calibration = self.calibrator.to_dict()
            self._notify_settings_changed(preset_changed=False)
        self._cal_head.clear()
        self._cal_blend.clear()
        return ok

    def reset_emotion(self) -> None:
        self.emotion.reset()

    def reset_calibration(self) -> None:
        self.calibrator.reset()
        self.settings.calibration = self.calibrator.to_dict()
        self._notify_settings_changed(preset_changed=False)

    def set_calibrator_tuning(
        self,
        expression_sensitivity: Optional[float] = None,
        deadzone: Optional[float] = None,
        head_sensitivity: Optional[float] = None,
        head_deadzone_deg: Optional[float] = None,
    ) -> None:
        if expression_sensitivity is not None:
            self.calibrator.blend_sensitivity = max(0.0, float(expression_sensitivity))
        if deadzone is not None:
            self.calibrator.deadzone = clamp(float(deadzone), 0.0, 0.9)
        if head_sensitivity is not None:
            self.calibrator.head_sensitivity = max(0.0, float(head_sensitivity))
        if head_deadzone_deg is not None:
            self.calibrator.head_deadzone_deg = max(0.0, float(head_deadzone_deg))

    # ------------------------------------------------------------------
    # frame processing (camera rate)
    # ------------------------------------------------------------------
    def process_frame(self, frame, timestamp_ms: int, now: Optional[float] = None) -> ProcessedFrame:
        t_start = time.perf_counter()
        now_t = float(self.clock() if now is None else now)

        t_engine = time.perf_counter()
        try:
            result = self.engine.process(frame, timestamp_ms)
        except Exception as exc:  # 엔진 예외로 루프가 죽지 않게
            result = None
            engine_ms = (time.perf_counter() - t_engine) * 1000.0
            self.frames_processed += 1
            self.frames_lost += 1
            self.engine_ms_window.append(engine_ms)
            self.total_ms_window.append((time.perf_counter() - t_start) * 1000.0)
            return ProcessedFrame(t=now_t, found=False, note=f"엔진 오류: {type(exc).__name__}", engine_ms=engine_ms)
        engine_ms = (time.perf_counter() - t_engine) * 1000.0
        s = self.settings
        out = ProcessedFrame(t=now_t, found=bool(result.found), engine_ms=engine_ms, note=getattr(result, "note", "") or "")

        dt = None if self._last_frame_time is None else (now_t - self._last_frame_time)
        if dt is not None and (not is_finite_number(dt) or dt <= 0.0):
            dt = None

        if result.found:
            self.frames_found += 1
            active = s.active_arkit()
            raw_blends = {
                k: clamp(sanitize_float(result.blendshapes.get(k, 0.0)), 0.0, 1.0) if result.blendshapes else 0.0
                for k in active
            }
            smoothed = self.blend_filter(raw_blends, dt) if active else {}

            sign_y, sign_p, sign_r = s.head_sign_yaw, s.head_sign_pitch, s.head_sign_roll
            raw_head = (
                sanitize_float(result.head_yaw) * sign_y,
                sanitize_float(result.head_pitch) * sign_p,
                sanitize_float(result.head_roll) * sign_r,
            )
            head_s = (
                self.head_filters["yaw"](raw_head[0], dt),
                self.head_filters["pitch"](raw_head[1], dt),
                self.head_filters["roll"](raw_head[2], dt),
            )

            if self._calibrating:
                self._cal_head.append(head_s)
                self._cal_blend.append(dict(smoothed))

            cal = self.calibrator
            sens = s.expression_sensitivity
            dz = s.deadzone
            calibrated = {
                k: cal.apply_blend(k, v, sensitivity=sens, deadzone=dz) for k, v in smoothed.items()
            }
            if s.enable_head_pose:
                yaw, pitch, roll = cal.apply_head(
                    head_s[0], head_s[1], head_s[2],
                    sensitivity=s.head_sensitivity,
                    deadzone_deg=s.head_deadzone_deg,
                )
            else:
                yaw = pitch = roll = 0.0
            out.blendshapes = calibrated
            out.head_yaw, out.head_pitch, out.head_roll = yaw, pitch, roll
            self.interp.push_sample(now_t, calibrated, yaw, pitch, roll)
            self._last_frame_time = now_t
        else:
            self.frames_lost += 1

        total_ms = (time.perf_counter() - t_start) * 1000.0
        out.total_ms = total_ms
        self.frames_processed += 1
        self.engine_ms_window.append(engine_ms)
        self.total_ms_window.append(total_ms)

        # 자동 부하 하향 (기본 OFF — 사용자가 켰을 때만)
        if s.auto_quality_scale:
            lowered = self.autoq.update(total_ms, s.fps, s.preset, now_t)
            if lowered is not None:
                self.auto_downgrade_count += 1
                self.last_auto_downgrade = lowered
                out.auto_downgraded_to = lowered
                self.settings.apply_preset(lowered)
                self.autoq.clear_window()
                self.apply_settings(self.settings)
                self._notify_settings_changed(preset_changed=True)
        return out

    # ------------------------------------------------------------------
    # output tick (60 Hz)
    # ------------------------------------------------------------------
    def output_tick(self, now: Optional[float] = None, send: bool = True) -> TickOutput:
        now_t = float(self.clock() if now is None else now)
        s = self.settings
        state: InterpOutput = self.interp.sample(now_t)

        head_on = bool(s.enable_head_pose)
        yaw = state.head_yaw if head_on else 0.0
        pitch = state.head_pitch if head_on else 0.0
        roll = state.head_roll if head_on else 0.0
        blends = dict(state.blendshapes)

        openxr: Optional[Dict[str, float]] = None
        if s.emit_openxr:
            mapped = arkit_to_openxr(blends)
            allowed = set(s.active_openxr())
            openxr = {k: v for k, v in mapped.items() if k in allowed}

        quat = quat_from_euler(yaw, pitch, roll)
        tick = TickOutput(
            t=now_t,
            blendshapes=blends,
            openxr=openxr,
            head_yaw=yaw,
            head_pitch=pitch,
            head_roll=roll,
            head_quat=quat,
            face_found=bool(state.face_found),
        )

        # --- 9감정 자동 판별 (히스테리시스 + 최소 유지 시간) --------------
        jaw_now = blends.get("jawOpen", 0.0)
        both_closed = min(blends.get("eyeBlinkLeft", 0.0), blends.get("eyeBlinkRight", 0.0)) >= 0.6
        if s.enable_emotion_engine:
            emo = self.emotion.update(blends, now_t, face_found=bool(state.face_found))
            tick.emotion = emo.emotion
            tick.emotion_id = emo.emotion_id
            tick.emotion_score = float(emo.score)
            tick.sprite_key = emo.sprite_key
        else:
            tick.emotion = "neutral"
            tick.emotion_id = 0
            tick.emotion_score = 0.0
            tick.sprite_key = EmotionEngine.sprite_key_for(
                "neutral", talking=jaw_now >= self.emotion.talk_threshold, both_closed=both_closed
            )
        emo_vmc: Dict[str, float] = (
            EmotionEngine.vmc_emotion_values(tick.emotion, tick.emotion_score if tick.face_found else 0.0)
            if s.enable_emotion_engine
            else {}
        )

        if send and self.senders_enabled:
            if self.vmc is not None and s.vmc_enabled:
                if s.vmc_blendshape_set == "openxr" and openxr is not None:
                    vmc_values = dict(openxr)
                else:
                    vmc_values = dict(blends)
                if emo_vmc:
                    vmc_values.update(emo_vmc)
                rep = self.vmc.send_frame(vmc_values, head_quat=quat, t=now_t, face_found=tick.face_found)
                tick.vmc_report = rep
                tick.packets_sent += rep.packets
                tick.values_sent += rep.values_sent
                tick.values_total += rep.values_total
            if self.vrchat is not None and s.vrchat_enabled:
                rep2 = self.vrchat.send_frame(
                    blends, head_yaw=yaw, head_pitch=pitch, head_roll=roll, t=now_t, face_found=tick.face_found
                )
                tick.vrchat_report = rep2
                tick.packets_sent += rep2.packets
                tick.values_sent += rep2.values_sent
                tick.values_total += rep2.values_total
                if s.enable_emotion_engine:
                    sent_packets = self.vrchat.send_emotion(tick.emotion_id, now_t)
                    tick.packets_sent += sent_packets
            if self.json_udp is not None and s.json_udp_enabled:
                payload = {
                    "t": now_t,
                    "found": tick.face_found,
                    "head": {"yaw": yaw, "pitch": pitch, "roll": roll, "quat": [quat[0], quat[1], quat[2], quat[3]]},
                    "blendshapes": blends,
                    "emotion": tick.emotion,
                    "emotion_id": tick.emotion_id,
                    "emotion_score": tick.emotion_score,
                    "sprite_key": tick.sprite_key,
                }
                if openxr is not None:
                    payload["openxr"] = openxr
                if self.json_udp.send(payload) > 0:
                    tick.packets_sent += 1
            if self.vts is not None and self.vts.running:
                normalized = compute_vts_normalized(blends, yaw, pitch, roll)
                bounds = self.vts.bounds if self.vts.bounds else None
                values = map_normalized_to_bounds(normalized, bounds)
                if values:
                    self.vts.submit(values, face_found=tick.face_found)

        self.packets_sent_total += tick.packets_sent
        self.ticks_total += 1
        self.last_tick = tick
        sink = self.frame_sink
        if send and sink is not None:
            try:
                sink(self.bridge_payload(tick))
            except Exception:
                pass
        return tick

    def bridge_payload(self, tick: TickOutput) -> Dict[str, object]:
        """로컬 WebSocket 브리지(`vrm-stage.html`)용 JSON 프레임."""
        return {
            "type": "frame",
            "t": round(float(tick.t), 4),
            "found": bool(tick.face_found),
            "emotion": tick.emotion,
            "emotion_id": int(tick.emotion_id),
            "emotion_score": round(float(tick.emotion_score), 4),
            "sprite_key": tick.sprite_key,
            "head": {
                "yaw": round(float(tick.head_yaw), 3),
                "pitch": round(float(tick.head_pitch), 3),
                "roll": round(float(tick.head_roll), 3),
                "quat": [round(float(v), 5) for v in tick.head_quat],
            },
            "blendshapes": {k: round(float(v), 4) for k, v in tick.blendshapes.items()},
            "openxr": (
                {k: round(float(v), 4) for k, v in tick.openxr.items()} if tick.openxr is not None else None
            ),
        }

    # ------------------------------------------------------------------
    # stats
    # ------------------------------------------------------------------
    def avg_ms(self, engine_only: bool = True) -> float:
        window = self.engine_ms_window if engine_only else self.total_ms_window
        if not window:
            return 0.0
        return sum(window) / len(window)

    @property
    def values_total(self) -> int:
        total = 0
        for sender in (self.vmc, self.vrchat):
            if sender is not None:
                total += sender.gate.values_total
        return total

    @property
    def values_sent(self) -> int:
        total = 0
        for sender in (self.vmc, self.vrchat):
            if sender is not None:
                total += sender.gate.values_sent
        return total

    @property
    def values_skipped(self) -> int:
        return max(0, self.values_total - self.values_sent)

    @property
    def saving_percent(self) -> float:
        total = self.values_total
        if total <= 0:
            return 0.0
        return 100.0 * (total - self.values_sent) / total

    def reset_stats(self) -> None:
        self.packets_sent_total = 0
        self.ticks_total = 0
        self.frames_processed = 0
        self.frames_found = 0
        self.frames_lost = 0
        self.engine_ms_window.clear()
        self.total_ms_window.clear()
        for sender in (self.vmc, self.vrchat):
            if sender is not None:
                sender.gate.reset()
                sender.packets_total = 0
                sender.frames_total = 0

    def close(self) -> None:
        self.close_senders()
        if self.vts is not None:
            try:
                self.vts.stop()
            except Exception:
                pass
        try:
            self.engine.close()
        except Exception:
            pass
