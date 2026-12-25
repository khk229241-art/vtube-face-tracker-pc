#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""VTuber Face Tracker PC — 실시간·경량·안정적인 얼굴 트래커 (Windows/macOS/Linux).

첫 화면은 딱 3가지만 보여준다: 한 줄 설명 + 주 버튼 `송출 시작` + `저사양 / 일반 / 고사양`.
모든 고급 설정은 `자세히 보기 ▾` 안에 접혀 있다.

CLI 예시
--------
  python app.py                              # GUI 실행
  python app.py --headless --mock --seconds 5
  python app.py --self-test --mock           # 3개 프리셋 모의 60프레임 비교 리포트
  python app.py --preset low                 # 저사양 프리셋으로 시작
  python app.py --list-cameras
  python app.py --diagnose                   # 비밀값 마스킹 진단 로그(logs/) 생성
  python app.py --self-heal                  # 수동 복구 점검·복구 실행
  python app.py --update-check               # 안전 업데이터 dry-run
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from tracker_core import __version__, performance as perf  # noqa: E402
from tracker_core.config import (  # noqa: E402
    TrackerSettings,
    default_config_path,
    load_config,
    save_config,
)
from tracker_core.engine_gnm_adapter import create_gnm_engine  # noqa: E402
from tracker_core.engine_mediapipe import (  # noqa: E402
    BaseEngine,
    CaptureService,
    EngineUnavailable,
    MediaPipeEngine,
    MockEngine,
)
from tracker_core.pipeline import TrackerPipeline  # noqa: E402

ENGINE_LABELS = {
    "mediapipe": "MediaPipe 기본(경량)",
    "gnm": "GNM Edge XXS(선택·랜드마크)",
    "mock": "모의(Mock · 테스트용)",
}
ENGINE_KEYS_BY_LABEL = {v: k for k, v in ENGINE_LABELS.items()}
TIER_LABELS_UI = {12: "12표정 (저사양)", 24: "24표정", 52: "전체 52표정", 68: "52표정 + OpenXR 68"}
PRESET_ONE_LINERS = {
    "low": "320×240 · 15fps · 기본 표정 12개 · 미리보기 꺼짐 — 오래된 노트북도 가볍게",
    "standard": "480×360 · 30fps · 표정 24개 — 대부분의 PC에 딱 맞아요 (추천)",
    "high": "640×480 · 60fps · 표정 52개 + OpenXR 68개 — 고성능 PC용",
}
STAGE3D_LABELS = {"standard": "일반", "high": "고품질 (그림자·안티앨리어싱·2× 픽셀)"}
STAGE3D_KEYS_BY_LABEL = {v: k for k, v in STAGE3D_LABELS.items()}
GPU_LABELS = {"cpu": "CPU (기본·안정)", "cuda": "CUDA (NVIDIA 안내 슬롯)", "directml": "DirectML (Windows 안내 슬롯)"}
GPU_KEYS_BY_LABEL = {v: k for k, v in GPU_LABELS.items()}
GNM_VARIANT_LABELS = {"edge_xxs": "GLR Edge XXS (~33MB · 경량)", "vit_large": "GLR ViT-Large (~1.6GB · 비실시간 안내)"}
GNM_VARIANT_KEYS_BY_LABEL = {v: k for k, v in GNM_VARIANT_LABELS.items()}
STAGE_BG_KEYS_BY_LABEL = {v[1]: k for k, v in __import__("tracker_core.builtin_pngtuber_stage", fromlist=["STAGE_BACKGROUNDS"]).STAGE_BACKGROUNDS.items()}


def resolve_path(p: str) -> str:
    path = Path(str(p))
    return str(path if path.is_absolute() else (APP_DIR / path))


def create_engine(settings: TrackerSettings, override: str | None = None) -> BaseEngine:
    name = override or settings.engine
    if name == "mock":
        return MockEngine(settings.width, settings.height, settings.fps)
    if name == "gnm":
        return create_gnm_engine(settings)
    return MediaPipeEngine(
        model_path=resolve_path(settings.mediapipe_model_path),
        head_signs={"yaw": settings.head_sign_yaw, "pitch": settings.head_sign_pitch, "roll": settings.head_sign_roll},
    )


# ===========================================================================
# Self-test (headless mock, 60 frames per preset)
# ===========================================================================
def _new_settings_copy(settings: TrackerSettings) -> TrackerSettings:
    copy, _ = TrackerSettings.from_dict(settings.to_dict())
    return copy


def run_mock_session(settings: TrackerSettings, frames: int = 60, send: bool = True, enable_vrchat: bool = True) -> dict:
    """Simulate `frames` input frames at settings.fps with 60Hz output ticks."""
    st = _new_settings_copy(settings)
    st.engine = "mock"
    st.vmc_enabled = True
    st.vrchat_enabled = bool(enable_vrchat)
    st.vts_enabled = False
    st.ws_bridge_enabled = False
    engine = MockEngine(st.width, st.height, st.fps)
    engine.load()
    pipe = TrackerPipeline(st, engine, senders_enabled=send)
    pipe.reset_stats()

    dt_in = 1.0 / float(st.fps)
    dt_out = 1.0 / float(st.output_hz)
    proc_ms = []
    eng_ms = []
    tick_ms = []
    wall0 = time.perf_counter()
    for i in range(frames):
        tf = i * dt_in
        ts_ms = int(round(tf * 1000.0))
        pf = pipe.process_frame(None, ts_ms, now=tf)
        proc_ms.append(pf.total_ms)
        eng_ms.append(pf.engine_ms)
        k = 0
        while True:
            tk = tf + k * dt_out
            if tk > tf + dt_in - 1e-9 or tk > frames * dt_in:
                break
            t0 = time.perf_counter()
            pipe.output_tick(now=tk, send=send)
            tick_ms.append((time.perf_counter() - t0) * 1000.0)
            k += 1
        if i == frames - 1:
            t0 = time.perf_counter()
            pipe.output_tick(now=frames * dt_in, send=send)
            tick_ms.append((time.perf_counter() - t0) * 1000.0)
    wall_ms = (time.perf_counter() - wall0) * 1000.0

    duration_s = frames / float(st.fps)
    result = {
        "preset": st.preset,
        "label": st.preset_label,
        "badge": st.badge_text,
        "resolution": f"{st.width}x{st.height}",
        "fps_in": st.fps,
        "fps_out": st.output_hz,
        "tier": st.blendshape_tier,
        "shapes": len(st.active_arkit()),
        "openxr_shapes": len(st.active_openxr()) if st.emit_openxr else 0,
        "duration_s": duration_s,
        "delta_threshold": st.delta_threshold,
        "frames": frames,
        "frames_processed": pipe.frames_processed,
        "frames_found": pipe.frames_found,
        "engine_ms_per_frame": (sum(eng_ms) / len(eng_ms)) if eng_ms else 0.0,
        "process_ms_per_frame": (sum(proc_ms) / len(proc_ms)) if proc_ms else 0.0,
        "output_tick_ms": (sum(tick_ms) / len(tick_ms)) if tick_ms else 0.0,
        "loop_wall_ms_per_input_frame": wall_ms / max(1, frames),
        "ticks": pipe.ticks_total,
        "values_total": pipe.values_total,
        "values_sent": pipe.values_sent,
        "values_skipped": pipe.values_skipped,
        "saving_percent": pipe.saving_percent,
        "packets_sent": pipe.packets_sent_total,
        "packets_per_sec": pipe.packets_sent_total / duration_s if duration_s > 0 else 0.0,
        "values_per_sec": pipe.values_total / duration_s if duration_s > 0 else 0.0,
        "last_emotion": pipe.last_tick.emotion if pipe.last_tick else "neutral",
    }
    pipe.close()
    return result


def print_self_test_table(rows: list[dict]) -> None:
    print()
    print("=== vtube-face-tracker-pc 자체 테스트 — 모의(Mock) 엔진 60프레임 x 프리셋 비교 ===")
    print("  * ms/frame 은 실제 벽시계 측정값이며 모의 엔진 기준입니다(MediaPipe 추론 비용 제외).")
    header = (
        f"{'프리셋':<8}{'해상도':<11}{'입력':>5}{'출력':>5}{'표정':>7}"
        f"{'엔진ms/f':>10}{'처리ms/f':>10}{'틱ms':>8}{'루프ms/f':>10}"
        f"{'값전송/전체':>14}{'절감%':>8}{'패킷':>8}{'패킷/초':>9}{'틱':>6}"
    )
    print(header)
    print("-" * 128)
    for r in rows:
        shapes_txt = f"{r['shapes']}+{r['openxr_shapes']}" if r.get("openxr_shapes") else str(r["shapes"])
        print(
            f"{r['label']:<8}{r['resolution']:<11}{r['fps_in']:>5}{int(r['fps_out']):>5}{shapes_txt:>7}"
            f"{r['engine_ms_per_frame']:>10.3f}{r['process_ms_per_frame']:>10.3f}{r['output_tick_ms']:>8.3f}"
            f"{r['loop_wall_ms_per_input_frame']:>10.3f}"
            f"{str(r['values_sent']) + '/' + str(r['values_total']):>14}{r['saving_percent']:>7.1f}%"
            f"{r['packets_sent']:>8}{r['packets_per_sec']:>9.1f}{r['ticks']:>6}"
        )
    print()


def cmd_self_test(args, base_settings: TrackerSettings) -> int:
    rows = []
    ok = True
    for key in perf.PRESET_ORDER:
        st = _new_settings_copy(base_settings)
        st.apply_preset(key)
        r = run_mock_session(st, frames=60, send=True, enable_vrchat=True)
        rows.append(r)
        if r["frames_processed"] != 60 or r["frames_found"] != 60:
            ok = False
    print_self_test_table(rows)
    print("[OK] 60프레임 x 3개 프리셋 무오류 완료" if ok else "[FAIL] 일부 프레임 처리 실패")
    if args.json:
        print(json.dumps(rows, ensure_ascii=False))
    return 0 if ok else 1


# ===========================================================================
# Headless run
# ===========================================================================
class MockFrameSource:
    """CaptureService 대신 settings.fps로 모의 프레임을 공급하는 스레드."""

    def __init__(self, fps: int, on_frame, on_status=None) -> None:
        self.fps = max(1, int(fps))
        self.on_frame = on_frame
        self.on_status = on_status
        self._stop = threading.Event()
        self._thread = None
        self.state = "중지됨"
        self.reconnects = 0
        self.drops = 0

    def _set(self, text: str) -> None:
        self.state = text
        if self.on_status:
            try:
                self.on_status(text)
            except Exception:
                pass

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self.run, name="mock-capture", daemon=True)
        self._thread.start()

    def update_target(self, width=None, height=None, fps=None) -> None:
        if fps:
            self.fps = max(1, int(fps))

    def request_stop(self) -> None:
        self._stop.set()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        t = self._thread
        if t is not None and t.is_alive():
            t.join(timeout=timeout)
        self._thread = None
        self._set("중지됨")

    def run(self) -> None:
        self._set("연결됨 (모의)")
        t0 = time.monotonic()
        i = 0
        while not self._stop.is_set():
            now = time.monotonic()
            target = t0 + i / float(self.fps)
            if now < target:
                self._stop.wait(min(target - now, 0.05))
                continue
            try:
                self.on_frame(None, int((time.monotonic() - t0) * 1000))
            except Exception:
                self.drops += 1
            i += 1


def cmd_list_cameras() -> int:
    try:
        import cv2
    except Exception as exc:
        print(f"opencv-python이 필요합니다: {exc}")
        return 1
    found = 0
    for idx in range(5):
        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        cap = cv2.VideoCapture(idx, backend)
        if cap is not None and cap.isOpened():
            ok, _ = cap.read()
            w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            print(f"카메라 {idx}: 사용 가능 ({w}x{h}){' ✓프레임' if ok else ' (프레임 읽기 실패)'}")
            found += 1
        cap.release()
    if found == 0:
        print("카메라를 찾지 못했습니다. 다른 앱(Zoom/디스코드/브라우저)이 카메라를 쓰고 있는지 확인하세요.")
    return 0


def cmd_headless(args, settings: TrackerSettings) -> int:
    from tracker_core.local_ws_bridge import BridgeServer, make_hello_payload

    settings.engine = "mock" if args.mock else settings.engine
    engine = create_engine(settings)
    try:
        engine.load()
    except EngineUnavailable as exc:
        print(f"[엔진 로드 실패]\n{exc}")
        return 2

    lock = threading.Lock()
    pipe_holder: dict = {}
    status = {"text": "시작 중"}
    stop = threading.Event()

    def on_frame(frame, ts_ms):
        with lock:
            pipe = pipe_holder.get("pipe")
            if pipe is not None:
                pipe.process_frame(frame, ts_ms)

    def on_status(text):
        status["text"] = text

    if settings.engine == "mock":
        source = MockFrameSource(settings.fps, on_frame, on_status)
    else:
        source = CaptureService(settings.camera_index, settings.width, settings.height, settings.fps, on_frame, on_status)
    pipe = TrackerPipeline(settings, engine)
    bridge = None
    if settings.ws_bridge_enabled:
        bridge = BridgeServer(
            host=settings.ws_bridge_host,
            port=settings.ws_bridge_port,
            hello_factory=lambda: make_hello_payload(__version__, settings.stage3d_quality, settings.vmc_blendshape_set),
        )
        if bridge.start():
            pipe.frame_sink = bridge.publish
    pipe_holder["pipe"] = pipe
    source.start()
    dt_out = 1.0 / float(settings.output_hz)
    start = time.monotonic()
    last_print = 0.0
    last_ticks = 0
    out_fps = 0.0
    try:
        while not stop.is_set():
            t0 = time.monotonic()
            pipe.output_tick()
            now = time.monotonic()
            if args.seconds > 0 and now - start >= args.seconds:
                break
            if now - last_print >= 1.0:
                ticks_delta = pipe.ticks_total - last_ticks
                out_fps = ticks_delta / (now - last_print) if last_print else 0.0
                last_ticks = pipe.ticks_total
                last_print = now
                print(
                    f"[{now - start:5.1f}s] 상태={status['text']} 입력FPS={pipe.frames_found / max(0.001, now - start):5.1f} "
                    f"출력FPS={out_fps:5.1f} ms/frame={pipe.avg_ms():6.2f} 절감={pipe.saving_percent:5.1f}% "
                    f"패킷={pipe.packets_sent_total} 감정={(pipe.last_tick.emotion if pipe.last_tick else '-')}"
                )
            sleep_s = dt_out - (time.monotonic() - t0)
            if sleep_s > 0:
                time.sleep(sleep_s)
    except KeyboardInterrupt:
        print("\n중지합니다…")
    finally:
        source.stop()
        if bridge is not None:
            bridge.stop()
        pipe.close()
    return 0


# ===========================================================================
# Tools CLI: diagnose / self-heal / update-check
# ===========================================================================
def cmd_diagnose(settings: TrackerSettings) -> int:
    from tracker_core.diagnostic_log import write_diagnostic_log

    path = write_diagnostic_log(APP_DIR / "logs", settings=settings, app_version=__version__, base_dir=APP_DIR)
    print(f"진단 로그 생성(비밀값 마스킹됨): {path}")
    return 0


def cmd_self_heal(settings_path: Path) -> int:
    from tracker_core.self_heal import apply_fixes, format_checks, format_fix_report, run_checks

    checks = run_checks(APP_DIR, settings_path)
    print("[점검]")
    print(format_checks(checks))
    report = apply_fixes(APP_DIR, settings_path, checks)
    print(format_fix_report(report))
    return 0


def cmd_update_check(settings: TrackerSettings) -> int:
    from tracker_core.safe_updater import format_update_report, update_tracker

    rep = update_tracker(APP_DIR, dry_run=True, current_version=__version__)
    print(format_update_report(rep))
    return 0 if rep.get("ok") else 1


def cmd_update_apply(settings: TrackerSettings) -> int:
    from tracker_core.safe_updater import format_update_report, update_tracker

    rep = update_tracker(APP_DIR, dry_run=False, current_version=__version__)
    print(format_update_report(rep))
    if rep.get("skipped_protected"):
        print("보호 경로(설정·아바타·로그·모델)는 건드리지 않았습니다: " + ", ".join(rep["skipped_protected"][:8]))
    return 0 if rep.get("ok") else 1


# ===========================================================================
# GUI (tkinter) — 처음 보는 사람 기준: 첫 화면은 3가지만
# ===========================================================================
C = {
    "bg": "#F4F6F8",
    "card": "#FFFFFF",
    "inset": "#EEF2F5",
    "text": "#0F1720",
    "sub": "#44515F",
    "border": "#64748B",
    "hair": "#CBD5E1",
    "accent": "#047857",
    "accent_hover": "#065F46",
    "on_accent": "#FFFFFF",
    "danger": "#B91C1C",
    "warn": "#92400E",
    "ok": "#047857",
    "badge_custom_bg": "#FEF3C7",
}


def _font(size: int = 10, bold: bool = False):
    family = "Malgun Gothic" if sys.platform == "win32" else ("Apple SD Gothic Neo" if sys.platform == "darwin" else "TkDefaultFont")
    return (family, size, "bold" if bold else "normal")


def run_gui(args, settings: TrackerSettings, config_path: Path) -> int:
    try:
        import tkinter as tk
    except Exception as exc:
        print(f"tkinter를 사용할 수 없습니다({exc}). `--headless` 모드나 Python 공식 설치본을 사용하세요.")
        return 2

    class TrackerApp(tk.Tk):
        def __init__(self) -> None:
            super().__init__()
            self.title("VTuber Face Tracker — 실시간 경량 얼굴 트래커")
            self.geometry("720x620")
            self.minsize(640, 560)
            self.configure(bg=C["bg"])
            self.settings = settings
            self.config_path = config_path
            self.pipeline: TrackerPipeline | None = None
            self.bridge = None
            self.running = False
            self.capture = None
            self.tick_thread: threading.Thread | None = None
            self.stop_event = threading.Event()
            self.frame_lock = threading.Lock()
            self.status_text = "준비됐어요 — '송출 시작'을 눌러 주세요"
            self.detail_status = ""
            self.tool_text = ""
            self.studio_text = ""
            self.vts_service = None
            self._syncing = False
            self._details_visible = False
            self._calibration_end_at = 0.0
            self._last_tick_count = 0
            self._last_tick_time = time.monotonic()
            self._in_fps_state = None
            self.out_fps = 0.0
            self.stage_window = None
            self._build_ui()
            self._sync_widgets_from_settings()
            self.protocol("WM_DELETE_WINDOW", self._on_close)
            self.after(150, self._refresh)

        # --------------------------------------------------------------
        # widgets
        # --------------------------------------------------------------
        def _btn(self, parent, text, command, kind="secondary", **kw):
            styles = {
                "primary": (C["accent"], C["on_accent"], C["accent_hover"], _font(14, True), dict(padx=16, pady=14)),
                "seg_on": (C["accent"], C["on_accent"], C["accent_hover"], _font(12, True), dict(padx=10, pady=12)),
                "seg_off": (C["card"], C["text"], C["inset"], _font(12, False), dict(padx=10, pady=12)),
                "secondary": (C["card"], C["text"], C["inset"], _font(10, False), dict(padx=10, pady=6)),
            }
            bg, fg, active, font, pad = styles.get(kind, styles["secondary"])
            return tk.Button(
                parent, text=text, command=command, bg=bg, fg=fg, activebackground=active, activeforeground=fg,
                disabledforeground="#64748B", relief="solid", bd=1, highlightthickness=0, font=font, cursor="hand2",
                **pad, **kw,
            )

        def _build_ui(self) -> None:
            root = tk.Frame(self, bg=C["bg"], padx=20, pady=16)
            root.pack(fill="both", expand=True)

            # 1) title + one-line easy description
            tk.Label(root, text="VTuber Face Tracker", bg=C["bg"], fg=C["text"], font=_font(17, True)).pack(anchor="w")
            tk.Label(
                root,
                text="웹캠으로 내 표정을 읽어서 버튜버 아바타를 움직여요. 버튼 한 번이면 시작!",
                bg=C["bg"], fg=C["sub"], font=_font(10),
            ).pack(anchor="w", pady=(2, 0))

            # 2) ONE primary button + single status line
            self.cta_button = self._btn(root, "▶  송출 시작", self._on_cta, kind="primary")
            self.cta_button.pack(fill="x", pady=(14, 6))
            self.status_line = tk.Label(root, text="● " + self.status_text, bg=C["bg"], fg=C["sub"], font=_font(11, True), anchor="w")
            self.status_line.pack(fill="x")

            # 3) three preset buttons + one-line easy description
            cap_row = tk.Frame(root, bg=C["bg"])
            cap_row.pack(fill="x", pady=(16, 0))
            tk.Label(cap_row, text="컴퓨터 사양에 맞게 골라 주세요 (나중에 언제든 바꿀 수 있어요)", bg=C["bg"], fg=C["sub"], font=_font(9)).pack(side="left")
            self.badge_label = tk.Label(cap_row, text="일반", bg=C["inset"], fg=C["text"], font=_font(9, True), padx=8, pady=2, highlightbackground=C["border"], highlightthickness=1)
            self.badge_label.pack(side="right")

            seg = tk.Frame(root, bg=C["bg"])
            seg.pack(fill="x", pady=(6, 4))
            self.seg_buttons = {}
            for key in perf.PRESET_ORDER:
                b = self._btn(seg, perf.PRESETS[key].label, lambda k=key: self._on_preset_click(k), kind="seg_off")
                b.pack(side="left", fill="x", expand=True, padx=(0, 8 if key != "high" else 0))
                self.seg_buttons[key] = b
            self.preset_desc = tk.Label(root, text=PRESET_ONE_LINERS["standard"], bg=C["bg"], fg=C["sub"], font=_font(10), anchor="w")
            self.preset_desc.pack(fill="x")

            # Everything else lives behind this single toggle (default collapsed)
            self.details_toggle = self._btn(root, "자세히 보기 ▾  (고급 설정 · 스테이지 · 아바타 제작 · 문제 해결)", self._toggle_details, kind="secondary")
            self.details_toggle.pack(fill="x", pady=(14, 0))

            self.details_outer = tk.Frame(root, bg=C["bg"])
            self._build_details(self.details_outer)

        def _scroll_area(self, parent, height=380):
            canvas = tk.Canvas(parent, bg=C["bg"], highlightthickness=0, height=height)
            sb = tk.Scrollbar(parent, orient="vertical", command=canvas.yview)
            inner = tk.Frame(canvas, bg=C["bg"])
            win = canvas.create_window((0, 0), window=inner, anchor="nw")
            canvas.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
            canvas.pack(side="left", fill="both", expand=True)

            def _on_conf(_e):
                canvas.configure(scrollregion=canvas.bbox("all"))

            def _on_canvas(_e):
                canvas.itemconfigure(win, width=canvas.winfo_width())

            inner.bind("<Configure>", _on_conf)
            canvas.bind("<Configure>", _on_canvas)

            def _wheel(event):
                delta = -1 * (event.delta // 120 if event.delta else 0)
                canvas.yview_scroll(int(delta) if delta else 0, "units")

            canvas.bind_all("<MouseWheel>", _wheel, add="+")
            return canvas, inner

        def _section(self, parent, title):
            card = tk.Frame(parent, bg=C["card"], highlightbackground=C["hair"], highlightthickness=1)
            card.pack(fill="x", pady=(0, 10))
            tk.Label(card, text=title, bg=C["card"], fg=C["text"], font=_font(11, True), anchor="w").pack(fill="x", padx=12, pady=(8, 2))
            body = tk.Frame(card, bg=C["card"], padx=12, pady=6)
            body.pack(fill="x")
            return body

        def _check(self, parent, label, var):
            return tk.Checkbutton(
                parent, text=label, variable=var, bg=C["card"], fg=C["text"], selectcolor=C["card"],
                activebackground=C["card"], activeforeground=C["text"], highlightthickness=0,
                font=_font(10), anchor="w", command=self._apply_from_widgets, padx=2, pady=2,
            )

        def _option(self, parent, label, var, options, row=0, col=0, width=20):
            tk.Label(parent, text=label, bg=C["card"], fg=C["sub"], font=_font(9)).grid(row=row * 2, column=col, sticky="w", padx=(0, 12))
            om = tk.OptionMenu(parent, var, *options, command=lambda _v: self._apply_from_widgets())
            om.configure(bg=C["card"], fg=C["text"], activebackground=C["inset"], highlightthickness=1, highlightbackground=C["border"], relief="flat", font=_font(10), width=width)
            om["menu"].configure(bg=C["card"], fg=C["text"], font=_font(10))
            om.grid(row=row * 2 + 1, column=col, sticky="w", padx=(0, 12), pady=(0, 6))
            return om

        def _entry(self, parent, label, var, width=18, show=None):
            box = tk.Frame(parent, bg=C["card"])
            box.pack(side="left", padx=(0, 10))
            tk.Label(box, text=label, bg=C["card"], fg=C["sub"], font=_font(9)).pack(anchor="w")
            ent = tk.Entry(box, textvariable=var, width=width, show=show or "", bg=C["card"], fg=C["text"], highlightthickness=1, highlightbackground=C["border"], highlightcolor=C["accent"], relief="flat", font=_font(10))
            ent.pack()
            ent.bind("<FocusOut>", lambda _e: self._apply_from_widgets())
            ent.bind("<Return>", lambda _e: self._apply_from_widgets())
            return ent

        def _build_details(self, outer) -> None:
            pad = tk.Frame(outer, bg=C["bg"], pady=8)
            pad.pack(fill="both", expand=True)
            canvas, inner = self._scroll_area(pad, height=360)
            self.details_canvas = canvas
            self.vars = {}

            # --- metrics ----------------------------------------------------
            body = self._section(inner, "현재 상태 요약")
            self.summary_vars = {}
            for key, cap in [("state", "연결 상태"), ("fps_in", "입력 FPS"), ("fps_out", "출력 FPS"), ("ms", "ms/frame"), ("save", "패킷 절감"), ("emotion", "감정")]:
                cell = tk.Frame(body, bg=C["card"])
                cell.pack(side="left", padx=(0, 14))
                tk.Label(cell, text=cap, bg=C["card"], fg=C["sub"], font=_font(8)).pack(anchor="w")
                var = tk.StringVar(value="—")
                tk.Label(cell, textvariable=var, bg=C["card"], fg=C["text"], font=_font(11, True)).pack(anchor="w")
                self.summary_vars[key] = var
            self.detail_status_label = tk.Label(body, text="", bg=C["card"], fg=C["sub"], font=_font(9), anchor="w", justify="left", wraplength=620)
            self.detail_status_label.pack(fill="x", pady=(6, 0))

            # --- feature toggles ---------------------------------------------
            body = self._section(inner, "기능별 ON/OFF (자유롭게 조절)")
            toggle_specs = [
                ("enable_head_pose", "고개 회전"), ("enable_eye_tracking", "눈·눈썹 (깜빡임·시선)"),
                ("enable_mouth_expression", "입·턱 표정"), ("enable_micro_expressions", "미세 표정 (볼·코·입술)"),
                ("enable_emotion_engine", "감정 엔진 (9감정 자동 판별)"), ("enable_preview", "미리보기 화면"),
                ("enable_interpolation", "자동 보간 (끊김 채움)"), ("auto_quality_scale", "자동 부하 하향"),
            ]
            grid = tk.Frame(body, bg=C["card"])
            grid.pack(fill="x")
            for i, (key, label) in enumerate(toggle_specs):
                var = tk.BooleanVar(value=bool(getattr(self.settings, key)))
                self.vars[key] = var
                self._check(grid, label, var).grid(row=i // 3, column=i % 3, sticky="w", padx=(0, 16))
            tk.Label(body, text="※ '자동 부하 하향'은 켰을 때만 동작해요. 나머지 기능은 내가 켠 대로 유지됩니다.", bg=C["card"], fg=C["sub"], font=_font(8), anchor="w").pack(fill="x", pady=(4, 0))

            # --- quality options ---------------------------------------------
            body = self._section(inner, "화질 · 표정 개수 (프리셋과 상관없이 자유 조정)")
            og = tk.Frame(body, bg=C["card"])
            og.pack(fill="x")
            self.var_res = tk.StringVar()
            self.var_fps_in = tk.StringVar()
            self.var_fps_out = tk.StringVar()
            self.var_tier = tk.StringVar()
            self.var_engine = tk.StringVar()
            self.var_cam = tk.StringVar()
            self.var_vmc_set = tk.StringVar()
            self.var_stage3d = tk.StringVar()
            self.var_gpu = tk.StringVar()
            self.var_gnm_variant = tk.StringVar()
            self.res_options = [f"{w}×{h}" for w, h in perf.RESOLUTIONS]
            self._option(og, "해상도", self.var_res, self.res_options, 0, 0)
            self._option(og, "입력 FPS", self.var_fps_in, ["10", "15", "24", "30", "45", "60"], 0, 1)
            self._option(og, "출력 보간 FPS", self.var_fps_out, ["30", "60"], 0, 2)
            self._option(og, "표정 개수", self.var_tier, [TIER_LABELS_UI[t] for t in perf.TIERS], 1, 0)
            self._option(og, "송출 엔진", self.var_engine, [ENGINE_LABELS[k] for k in ("mediapipe", "gnm", "mock")], 1, 1)
            self._option(og, "카메라 번호", self.var_cam, ["0", "1", "2", "3", "4"], 1, 2)
            self._option(og, "VMC 표정 이름셋", self.var_vmc_set, ["arkit", "openxr"], 2, 0)
            self._option(og, "3D 스테이지 품질", self.var_stage3d, list(STAGE3D_LABELS.values()), 2, 1, width=24)
            self._option(og, "GPU 델리게이트 (안내)", self.var_gpu, list(GPU_LABELS.values()), 2, 2, width=22)
            self._option(og, "GNM 모델 변형 (선택)", self.var_gnm_variant, list(GNM_VARIANT_LABELS.values()), 3, 0, width=26)

            # --- sliders ----------------------------------------------------
            body = self._section(inner, "세부 수치")
            sliders = [
                ("smoothing_min_cutoff", "스무딩 min_cutoff", 0.5, 5.0, 0.1, "{:.1f}"),
                ("smoothing_beta", "반응성 beta", 0.0, 0.3, 0.01, "{:.2f}"),
                ("expression_sensitivity", "표정 감도", 0.3, 2.5, 0.05, "{:.2f}"),
                ("deadzone", "데드존", 0.0, 0.2, 0.005, "{:.3f}"),
                ("delta_threshold", "델타 임계값", 0.0, 0.1, 0.001, "{:.3f}"),
                ("max_extrapolate_ms", "최대 외삽 ms", 0.0, 300.0, 5.0, "{:.0f}"),
                ("neutral_after_ms", "미감지 복귀 ms", 200.0, 1500.0, 10.0, "{:.0f}"),
            ]
            self.var_sliders = {}
            for key, label, lo, hi, res, fmt in sliders:
                row = tk.Frame(body, bg=C["card"])
                row.pack(fill="x", pady=1)
                tk.Label(row, text=label, bg=C["card"], fg=C["text"], width=18, anchor="w", font=_font(10)).pack(side="left")
                val_label = tk.Label(row, text="", bg=C["card"], fg=C["sub"], width=7, anchor="e", font=_font(9))
                val_label.pack(side="right")
                var = tk.DoubleVar(value=float(getattr(self.settings, key)))
                self.var_sliders[key] = var
                tk.Scale(
                    row, variable=var, from_=lo, to=hi, resolution=res, orient="horizontal", showvalue=False,
                    bg=C["card"], fg=C["text"], troughcolor=C["inset"], activebackground=C["accent"],
                    highlightthickness=0, bd=0, length=360,
                    command=lambda v, k=key, lab=val_label, f=fmt: self._on_slider(k, v, lab, f),
                ).pack(side="left", fill="x", expand=True, padx=(0, 8))

            # --- outputs ----------------------------------------------------
            body = self._section(inner, "출력 대상 (버츄얼 프로그램 연결)")
            out_row = tk.Frame(body, bg=C["card"])
            out_row.pack(fill="x")
            self.var_vmc_enabled = tk.BooleanVar(value=self.settings.vmc_enabled)
            self.var_vrchat_enabled = tk.BooleanVar(value=self.settings.vrchat_enabled)
            self.var_json_enabled = tk.BooleanVar(value=self.settings.json_udp_enabled)
            self.var_vts_enabled = tk.BooleanVar(value=self.settings.vts_enabled)
            self.var_bridge_enabled = tk.BooleanVar(value=self.settings.ws_bridge_enabled)
            for var, text in [
                (self.var_vmc_enabled, "VMC 39539 (VSeeFace·Warudo·VNyan)"),
                (self.var_vrchat_enabled, "VRChat OSC 9000"),
                (self.var_json_enabled, "JSON UDP 39540"),
                (self.var_vts_enabled, "VTube Studio WS 8001"),
                (self.var_bridge_enabled, "3D 웹 스테이지 브리지 39540"),
            ]:
                tk.Checkbutton(out_row, text=text, variable=var, bg=C["card"], fg=C["text"], selectcolor=C["card"], activebackground=C["card"], highlightthickness=0, font=_font(9), command=self._apply_from_widgets).pack(anchor="w")
            addr = tk.Frame(body, bg=C["card"])
            addr.pack(fill="x", pady=(4, 0))
            self.var_vmc_host = tk.StringVar(value=self.settings.vmc_host)
            self.var_vmc_port = tk.StringVar(value=str(self.settings.vmc_port))
            self.var_vrchat_port = tk.StringVar(value=str(self.settings.vrchat_port))
            self.var_vts_url = tk.StringVar(value=self.settings.vts_url)
            self._entry(addr, "VMC IP", self.var_vmc_host, 12)
            self._entry(addr, "VMC 포트", self.var_vmc_port, 6)
            self._entry(addr, "VRChat 포트", self.var_vrchat_port, 6)
            self._entry(addr, "VTS 주소", self.var_vts_url, 20)

            # --- calibration ------------------------------------------------
            body = self._section(inner, "정면 캘리브레이션")
            cal_row = tk.Frame(body, bg=C["card"])
            cal_row.pack(fill="x")
            self.cal_button = self._btn(cal_row, "정면 캘리브레이션 (1초)", self._on_calibrate, kind="secondary")
            self.cal_button.pack(side="left", padx=(0, 8))
            self._btn(cal_row, "캘리브레이션 초기화", self._on_calibrate_reset, kind="secondary").pack(side="left")

            # --- stages -----------------------------------------------------
            body = self._section(inner, "버츄얼 스테이지 (2D · 3D)")
            st_row = tk.Frame(body, bg=C["card"])
            st_row.pack(fill="x")
            self._btn(st_row, "2D PNGTuber 스테이지 열기", self._open_stage, kind="secondary").pack(side="left", padx=(0, 8))
            tk.Label(body, text="3D VRM 스테이지: docs/vrm-stage.html 을 브라우저에서 열면 자동 연결 (ws://127.0.0.1:39540)", bg=C["card"], fg=C["sub"], font=_font(9), anchor="w").pack(fill="x", pady=(4, 0))
            bg_row = tk.Frame(body, bg=C["card"])
            bg_row.pack(fill="x", pady=(2, 0))
            self.var_stage_bg = tk.StringVar(value=__import__("tracker_core.builtin_pngtuber_stage", fromlist=["background_label"]).background_label(self.settings.stage_background))
            self.var_stage_bounce = tk.BooleanVar(value=self.settings.stage_bounce)
            self._option(bg_row, "2D 스테이지 배경", self.var_stage_bg, [v[1] for v in __import__("tracker_core.builtin_pngtuber_stage", fromlist=["STAGE_BACKGROUNDS"]).STAGE_BACKGROUNDS.values()], 0, 0, width=24)
            self._check(bg_row, "말하기/감정 바운스", self.var_stage_bounce).grid(row=1, column=1, sticky="w")
            self.bridge_status_label = tk.Label(body, text="브리지: 중지됨", bg=C["card"], fg=C["sub"], font=_font(9), anchor="w")
            self.bridge_status_label.pack(fill="x", pady=(2, 0))

            # --- avatar studio ---------------------------------------------
            body = self._section(inner, "아바타 스튜디오 · AI 제작 (무료, 기본 꺼짐 · 버튼을 누를 때만 실행)")
            arow = tk.Frame(body, bg=C["card"])
            arow.pack(fill="x")
            self.var_avatar_app = tk.StringVar()
            self.var_avatar_custom = tk.StringVar()
            self.var_avatar_desc = tk.StringVar()
            self.var_avatar_scope = tk.StringVar()
            self.var_ai_mode = tk.StringVar()
            self.var_sd_url = tk.StringVar()
            self.var_openai_base = tk.StringVar()
            self.var_openai_key = tk.StringVar()
            self.var_openai_model = tk.StringVar()
            self.var_vrm_path = tk.StringVar()
            from tracker_core.avatar_studio import AI_MODES, SCOPES, app_choices

            self._avatar_choices = app_choices()
            self._avatar_label_to_id = {lab: aid for aid, lab in self._avatar_choices}
            self._ai_labels = [lab for _k, lab in AI_MODES]
            self._ai_label_to_key = {lab: k for k, lab in AI_MODES}
            self._scope_labels = [lab for _k, lab in SCOPES]
            self._scope_label_to_key = {lab: k for k, lab in SCOPES}
            self._option(arow, "무료 제작 앱", self.var_avatar_app, [lab for _k, lab in self._avatar_choices], 0, 0, width=24)
            self._option(arow, "AI 이미지 모드", self.var_ai_mode, self._ai_labels, 0, 1, width=30)
            self._option(arow, "이미지 개수", self.var_avatar_scope, self._scope_labels, 1, 0, width=24)
            self._option(body, "사용자 지정 제작 앱(.exe) 경로", self.var_avatar_custom, ["(경로를 입력하고 Enter — 목록은 안내용)"], 2, 0, width=24)
            tk.Label(body, text="※ 아래 칸에 .exe 경로를 직접 입력·저장할 수 있어요. 앱이 자동으로 실행하지는 않아요.", bg=C["card"], fg=C["sub"], font=_font(8), anchor="w").pack(fill="x")
            rowd = tk.Frame(body, bg=C["card"])
            rowd.pack(fill="x", pady=(2, 0))
            self._entry(rowd, "캐릭터 한 줄 설명 (예: 파란 머리 고양이 후드 2D 캐릭터)", self.var_avatar_desc, 40)
            rowu = tk.Frame(body, bg=C["card"])
            rowu.pack(fill="x", pady=(2, 0))
            self._entry(rowu, "로컬 SD WebUI 주소", self.var_sd_url, 18)
            self._entry(rowu, "API base URL", self.var_openai_base, 20)
            self._entry(rowu, "API 키(본인 것·로컬 저장)", self.var_openai_key, 16, show="*")
            self._entry(rowu, "모델", self.var_openai_model, 12)
            abtn = tk.Frame(body, bg=C["card"])
            abtn.pack(fill="x", pady=(6, 0))
            self._btn(abtn, "프롬프트 4/12종 생성 (무료)", self._studio_prompts, kind="secondary").pack(side="left", padx=(0, 6))
            self._btn(abtn, "이미지 생성 (선택 모드·내가 누를 때만)", self._studio_generate, kind="secondary").pack(side="left", padx=(0, 6))
            self._btn(abtn, "PNGTuber 팩 만들기", self._studio_pack, kind="secondary").pack(side="left", padx=(0, 6))
            vrow = tk.Frame(body, bg=C["card"])
            vrow.pack(fill="x", pady=(6, 0))
            self._entry(vrow, "VRM 파일 경로 (.vrm)", self.var_vrm_path, 42)
            self._btn(vrow, "VRM 리깅·표정 점검", self._studio_vrm_check, kind="secondary").pack(side="left", padx=(0, 6))
            self.studio_output_label = tk.Label(body, text="(결과가 여기에 표시돼요)", bg=C["card"], fg=C["sub"], font=_font(9), anchor="w", justify="left", wraplength=620)
            self.studio_output_label.pack(fill="x", pady=(6, 0))

            # --- preview meter ----------------------------------------------
            body = self._section(inner, "미리보기 · 주요 표정")
            self.meter_canvas = tk.Canvas(body, height=130, width=600, bg=C["card"], highlightthickness=0)
            self.meter_canvas.pack(fill="x")

            # --- troubleshooting tools --------------------------------------
            body = self._section(inner, "문제 해결 · 도구")
            trow = tk.Frame(body, bg=C["card"])
            trow.pack(fill="x")
            self._btn(trow, "진단 로그 내보내기 (비밀값 가림)", self._tool_diagnose, kind="secondary").pack(side="left", padx=(0, 6))
            self._btn(trow, "자동 복구 점검 실행", self._tool_self_heal, kind="secondary").pack(side="left", padx=(0, 6))
            self._btn(trow, "업데이트 확인 (미리보기)", self._tool_update_check, kind="secondary").pack(side="left", padx=(0, 6))
            self._btn(trow, "프리셋 기본값으로 복원", self._on_restore_defaults, kind="secondary").pack(side="left", padx=(0, 6))
            self.tool_output_label = tk.Label(body, text="", bg=C["card"], fg=C["sub"], font=_font(9), anchor="w", justify="left", wraplength=620)
            self.tool_output_label.pack(fill="x", pady=(6, 0))

        # --------------------------------------------------------------
        # widget <-> settings sync
        # --------------------------------------------------------------
        def _sync_widgets_from_settings(self) -> None:
            self._syncing = True
            s = self.settings
            try:
                from tracker_core.avatar_studio import AvatarStudioConfig
                from tracker_core.builtin_pngtuber_stage import background_label

                for key, var in self.vars.items():
                    var.set(bool(getattr(s, key)))
                self.var_res.set(f"{s.width}×{s.height}")
                self.var_fps_in.set(str(s.fps))
                self.var_fps_out.set(str(int(s.output_hz)))
                self.var_tier.set(TIER_LABELS_UI.get(int(s.blendshape_tier), TIER_LABELS_UI[52]))
                self.var_vmc_set.set(s.vmc_blendshape_set)
                self.var_engine.set(ENGINE_LABELS.get(s.engine, ENGINE_LABELS["mediapipe"]))
                self.var_cam.set(str(s.camera_index))
                self.var_stage3d.set(STAGE3D_LABELS.get(s.stage3d_quality, STAGE3D_LABELS["standard"]))
                self.var_gpu.set(GPU_LABELS.get(s.gpu_delegate, GPU_LABELS["cpu"]))
                self.var_gnm_variant.set(GNM_VARIANT_LABELS.get(s.gnm_model_variant, GNM_VARIANT_LABELS["edge_xxs"]))
                for key, var in self.var_sliders.items():
                    var.set(float(getattr(s, key)))
                self.var_vmc_enabled.set(s.vmc_enabled)
                self.var_vrchat_enabled.set(s.vrchat_enabled)
                self.var_json_enabled.set(s.json_udp_enabled)
                self.var_vts_enabled.set(s.vts_enabled)
                self.var_bridge_enabled.set(s.ws_bridge_enabled)
                self.var_vmc_host.set(s.vmc_host)
                self.var_vmc_port.set(str(s.vmc_port))
                self.var_vrchat_port.set(str(s.vrchat_port))
                self.var_vts_url.set(s.vts_url)
                self.var_stage_bg.set(background_label(s.stage_background))
                self.var_stage_bounce.set(bool(s.stage_bounce))
                cfg = AvatarStudioConfig.from_dict(s.avatar_studio)
                self.var_avatar_app.set(dict(self._avatar_choices).get(cfg.chosen_app, self._avatar_choices[0][1]))
                self.var_avatar_custom.set(cfg.custom_app_path)
                self.var_avatar_desc.set(cfg.character_description)
                self.var_avatar_scope.set(self._scope_labels[0] if cfg.image_scope == "basic4" else self._scope_labels[1])
                self.var_ai_mode.set(next((lab for k, lab in __import__("tracker_core.avatar_studio", fromlist=["AI_MODES"]).AI_MODES if k == cfg.ai_mode), self._ai_labels[0]))
                self.var_sd_url.set(cfg.local_sd_url)
                self.var_openai_base.set(cfg.openai_base_url)
                self.var_openai_key.set(cfg.openai_api_key)
                self.var_openai_model.set(cfg.openai_model)
            finally:
                self._syncing = False
            self._refresh_badge()
            self._refresh_preset_buttons()
            self._refresh_preset_desc()

        def _refresh_badge(self) -> None:
            self.badge_label.configure(text=self.settings.badge_text)
            if self.settings.is_custom:
                self.badge_label.configure(bg=C["badge_custom_bg"], fg=C["warn"])
            else:
                self.badge_label.configure(bg=C["inset"], fg=C["text"])

        def _refresh_preset_buttons(self) -> None:
            cur = perf.normalize_preset_key(self.settings.preset)
            for key, btn in self.seg_buttons.items():
                active = cur == key
                btn.configure(bg=C["accent"] if active else C["card"], fg=C["on_accent"] if active else C["text"])

        def _refresh_preset_desc(self) -> None:
            cur = perf.normalize_preset_key(self.settings.preset)
            text = PRESET_ONE_LINERS[cur]
            if self.settings.is_custom:
                text += "  ·  세부 설정을 바꿔서 '사용자 조정' 상태예요"
            self.preset_desc.configure(text=text)

        def _avatar_config_from_widgets(self):
            from tracker_core.avatar_studio import AvatarStudioConfig

            cfg = AvatarStudioConfig.from_dict(self.settings.avatar_studio)
            cfg.chosen_app = self._avatar_label_to_id.get(self.var_avatar_app.get(), cfg.chosen_app)
            cfg.custom_app_path = self.var_avatar_custom.get().strip()
            cfg.character_description = self.var_avatar_desc.get().strip()
            cfg.image_scope = self._scope_label_to_key.get(self.var_avatar_scope.get(), "basic4")
            cfg.ai_mode = self._ai_label_to_key.get(self.var_ai_mode.get(), "prompt_only")
            cfg.local_sd_url = self.var_sd_url.get().strip() or "http://127.0.0.1:7860"
            cfg.openai_base_url = self.var_openai_base.get().strip() or "https://api.openai.com/v1"
            cfg.openai_api_key = self.var_openai_key.get().strip()
            cfg.openai_model = self.var_openai_model.get().strip() or "gpt-image-1"
            cfg.normalize()
            return cfg

        def _apply_from_widgets(self) -> None:
            if self._syncing:
                return
            s = self.settings
            self._syncing = True
            try:
                for key, var in self.vars.items():
                    setattr(s, key, bool(var.get()))
                res = self.var_res.get().replace("×", "x").split("x")
                if len(res) == 2 and res[0].strip().isdigit() and res[1].strip().isdigit():
                    s.width, s.height = int(res[0]), int(res[1])
                try:
                    s.fps = int(float(self.var_fps_in.get()))
                except ValueError:
                    pass
                try:
                    s.output_hz = float(int(float(self.var_fps_out.get())))
                except ValueError:
                    pass
                for t, lab in TIER_LABELS_UI.items():
                    if lab == self.var_tier.get():
                        s.blendshape_tier = t
                        break
                s.vmc_blendshape_set = self.var_vmc_set.get() if self.var_vmc_set.get() in ("arkit", "openxr") else "arkit"
                s.engine = ENGINE_KEYS_BY_LABEL.get(self.var_engine.get(), s.engine)
                try:
                    s.camera_index = max(0, int(float(self.var_cam.get())))
                except ValueError:
                    pass
                s.stage3d_quality = STAGE3D_KEYS_BY_LABEL.get(self.var_stage3d.get(), "standard")
                s.gpu_delegate = GPU_KEYS_BY_LABEL.get(self.var_gpu.get(), "cpu")
                s.gnm_model_variant = GNM_VARIANT_KEYS_BY_LABEL.get(self.var_gnm_variant.get(), "edge_xxs")
                for key, var in self.var_sliders.items():
                    try:
                        setattr(s, key, float(var.get()))
                    except (TypeError, ValueError):
                        pass
                s.vmc_enabled = bool(self.var_vmc_enabled.get())
                s.vrchat_enabled = bool(self.var_vrchat_enabled.get())
                s.json_udp_enabled = bool(self.var_json_enabled.get())
                s.vts_enabled = bool(self.var_vts_enabled.get())
                s.ws_bridge_enabled = bool(self.var_bridge_enabled.get())
                s.vmc_host = self.var_vmc_host.get().strip() or "127.0.0.1"
                for attr, var in (("vmc_port", self.var_vmc_port), ("vrchat_port", self.var_vrchat_port)):
                    try:
                        setattr(s, attr, int(float(var.get())))
                    except ValueError:
                        pass
                s.vts_url = self.var_vts_url.get().strip() or "ws://127.0.0.1:8001"
                s.stage_background = STAGE_BG_KEYS_BY_LABEL.get(self.var_stage_bg.get(), s.stage_background)
                s.stage_bounce = bool(self.var_stage_bounce.get())
                s.avatar_studio = self._avatar_config_from_widgets().to_dict()
                s.normalize()
                if self.pipeline is not None:
                    self.pipeline.set_calibrator_tuning(
                        expression_sensitivity=s.expression_sensitivity,
                        deadzone=s.deadzone,
                        head_sensitivity=s.head_sensitivity,
                        head_deadzone_deg=s.head_deadzone_deg,
                    )
                    self.pipeline.apply_settings(s, rebuild_senders=False)
                self._sync_vts_service()
            finally:
                self._syncing = False
            self._refresh_badge()
            self._refresh_preset_desc()
            self._refresh_stage_settings()

        def _refresh_stage_settings(self) -> None:
            win = self.stage_window
            if win is not None:
                try:
                    win.set_background(self.settings.stage_background)
                    win._bounce = bool(self.settings.stage_bounce)
                    win._bounce_var.set(bool(self.settings.stage_bounce))
                except Exception:
                    pass
            if self.bridge is not None:
                self.bridge.hello_factory = lambda: __import__("tracker_core.local_ws_bridge", fromlist=["make_hello_payload"]).make_hello_payload(
                    __version__, self.settings.stage3d_quality, self.settings.vmc_blendshape_set
                )

        # --------------------------------------------------------------
        # VTube Studio optional service
        # --------------------------------------------------------------
        def _sync_vts_service(self) -> None:
            s = self.settings
            want = bool(s.vts_enabled and self.running)
            if want and self.vts_service is None:
                try:
                    from tracker_core.vts_ws_client import VtsSenderService
                except Exception as exc:
                    self.detail_status = f"VTS 모듈 오류: {exc}"
                    return
                svc = VtsSenderService(
                    url=s.vts_url, plugin_name=s.vts_plugin_name, plugin_developer=s.vts_plugin_developer,
                    token=s.vts_token, on_status=lambda text: self._set_detail(f"VTube Studio: {text}"),
                    on_token=lambda tok: self._remember_vts_token(tok),
                )
                self.vts_service = svc
                if self.pipeline is not None:
                    self.pipeline.vts = svc
                if not svc.start():
                    self._set_detail(svc.status)
            elif not want and self.vts_service is not None:
                try:
                    self.vts_service.stop()
                except Exception:
                    pass
                self.vts_service = None
                if self.pipeline is not None:
                    self.pipeline.vts = None

        def _remember_vts_token(self, token: str) -> None:
            self.settings.vts_token = token
            try:
                save_config(self.config_path, self.settings)
            except OSError:
                pass

        # --------------------------------------------------------------
        # actions
        # --------------------------------------------------------------
        def _set_detail(self, text: str) -> None:
            self.detail_status = text
            try:
                self.detail_status_label.configure(text=text)
            except Exception:
                pass

        def _on_slider(self, key: str, value: str, lab=None, fmt="{:.2f}") -> None:
            if lab is not None:
                try:
                    lab.configure(text=fmt.format(float(value)))
                except Exception:
                    pass
            if self._syncing:
                return
            try:
                setattr(self.settings, key, float(value))
            except ValueError:
                return
            self.settings.normalize()
            if self.pipeline is not None:
                self.pipeline.set_calibrator_tuning(
                    expression_sensitivity=self.settings.expression_sensitivity,
                    deadzone=self.settings.deadzone,
                    head_sensitivity=self.settings.head_sensitivity,
                    head_deadzone_deg=self.settings.head_deadzone_deg,
                )
                self.pipeline.apply_settings(self.settings, rebuild_senders=False)
            self._refresh_badge()
            self._refresh_preset_desc()

        def _on_preset_click(self, key: str) -> None:
            if self.pipeline is not None:
                self.pipeline.apply_preset(key, auto=False)
            else:
                self.settings.apply_preset(key)
            self._sync_widgets_from_settings()
            if self.capture is not None:
                self.capture.update_target(self.settings.width, self.settings.height, self.settings.fps)
            self._set_detail(f"'{self.settings.preset_label}' 추천 설정을 적용했어요. 세부 항목은 언제든 자유롭게 바꿀 수 있어요.")

        def _on_restore_defaults(self) -> None:
            if self.pipeline is not None:
                self.pipeline.restore_preset_defaults()
            else:
                self.settings.apply_preset(self.settings.preset)
            self._sync_widgets_from_settings()
            self._set_detail(f"'{self.settings.preset_label}' 프리셋 기본값으로 되돌렸어요.")

        def _toggle_details(self) -> None:
            if self._details_visible:
                self.details_outer.pack_forget()
                self._details_visible = False
                self.details_toggle.configure(text="자세히 보기 ▾  (고급 설정 · 스테이지 · 아바타 제작 · 문제 해결)")
                self.geometry("720x620")
            else:
                self.details_outer.pack(fill="both", expand=True, pady=(6, 0))
                self._details_visible = True
                self.details_toggle.configure(text="자세히 접기 ▴")
                self.geometry("760x900")

        def _on_cta(self) -> None:
            if self.running:
                self._stop_tracking()
            else:
                self._start_tracking()

        def _start_tracking(self) -> None:
            if self.running:
                return
            self.settings.normalize()
            try:
                save_config(self.config_path, self.settings)
            except OSError as exc:
                self._set_detail(f"설정 저장 실패: {exc}")
            self.cta_button.configure(state="disabled", text="준비 중…")
            self.status_text = "준비 중…"
            self._refresh_status_line()
            threading.Thread(target=self._start_worker, name="start-worker", daemon=True).start()

        def _start_worker(self) -> None:
            try:
                engine = create_engine(self.settings)
                engine.load()
            except EngineUnavailable as exc:
                self.after(0, lambda msg=str(exc): self._start_failed(msg))
                return
            except Exception as exc:
                self.after(0, lambda msg=f"{type(exc).__name__}: {exc}": self._start_failed(msg))
                return
            self.after(0, lambda: self._start_ready(engine))

        def _start_failed(self, message: str) -> None:
            self.cta_button.configure(state="normal", text="▶  송출 시작")
            self.status_text = "시작하지 못했어요 — '자세히 보기'의 안내를 확인하세요"
            self._set_detail(message)
            self._refresh_status_line()

        def _start_ready(self, engine: BaseEngine) -> None:
            from tracker_core.local_ws_bridge import BridgeServer, make_hello_payload

            if engine.name.startswith("GNM"):
                self._set_detail(
                    "GNM GLR Edge XXS는 729개 랜드마크만 출력해요(블렌드셰이프 없음). "
                    "표정 송출이 필요하면 MediaPipe 기본 엔진을 골라 주세요."
                )
            pipe = TrackerPipeline(self.settings, engine)
            pipe.on_settings_changed = self._on_pipeline_settings_changed
            # local WebSocket bridge for the 3D VRM web stage
            if self.settings.ws_bridge_enabled:
                bridge = BridgeServer(
                    host=self.settings.ws_bridge_host,
                    port=self.settings.ws_bridge_port,
                    hello_factory=lambda: make_hello_payload(__version__, self.settings.stage3d_quality, self.settings.vmc_blendshape_set),
                    on_status=lambda text: self.after(0, lambda t=text: self.bridge_status_label.configure(text=f"브리지: {t}")),
                )
                if bridge.start():
                    self.bridge = bridge
                    pipe.frame_sink = bridge.publish
            if self.settings.vts_enabled:
                self._sync_vts_service()
            self.pipeline = pipe
            self.stop_event.clear()

            def on_frame(frame, ts_ms):
                with self.frame_lock:
                    p = self.pipeline
                    if p is not None and not self.stop_event.is_set():
                        p.process_frame(frame, ts_ms)

            def on_status(text):
                self.status_text = str(text)
                try:
                    self.after(0, self._refresh_status_line)
                except Exception:
                    pass

            if self.settings.engine == "mock":
                self.capture = MockFrameSource(self.settings.fps, on_frame, on_status)
            else:
                self.capture = CaptureService(self.settings.camera_index, self.settings.width, self.settings.height, self.settings.fps, on_frame, on_status)
            self.capture.start()
            self.running = True
            self._last_tick_time = time.monotonic()
            self._last_tick_count = 0
            self.tick_thread = threading.Thread(target=self._tick_loop, name="output-ticker", daemon=True)
            self.tick_thread.start()
            self.cta_button.configure(state="normal", text="■  송출 중지")
            self._refresh_status_line()

        def _tick_loop(self) -> None:
            while not self.stop_event.is_set():
                dt_out = 1.0 / max(15.0, float(self.settings.output_hz))
                t0 = time.monotonic()
                pipe = self.pipeline
                if pipe is not None:
                    try:
                        pipe.output_tick()
                    except Exception:
                        pass
                sleep_s = dt_out - (time.monotonic() - t0)
                if sleep_s > 0:
                    self.stop_event.wait(sleep_s)

        def _stop_tracking(self) -> None:
            self.stop_event.set()
            cap = self.capture
            self.capture = None
            if cap is not None:
                try:
                    cap.request_stop()
                    cap.stop()
                except Exception:
                    pass
            pipe = self.pipeline
            self.pipeline = None
            if pipe is not None:
                try:
                    pipe.close()
                except Exception:
                    pass
            if self.bridge is not None:
                try:
                    self.bridge.stop()
                except Exception:
                    pass
                self.bridge = None
                try:
                    self.bridge_status_label.configure(text="브리지: 중지됨")
                except Exception:
                    pass
            self.running = False
            self.status_text = "준비됐어요 — '송출 시작'을 눌러 주세요"
            self.cta_button.configure(state="normal", text="▶  송출 시작")
            self._refresh_status_line()
            try:
                save_config(self.config_path, self.settings)
            except OSError:
                pass

        def _on_pipeline_settings_changed(self, new_settings, preset_changed: bool) -> None:
            if not preset_changed:
                return

            def _do():
                if self.capture is not None:
                    self.capture.update_target(new_settings.width, new_settings.height, new_settings.fps)
                self._sync_widgets_from_settings()
                if self.pipeline is not None and self.pipeline.last_auto_downgrade and not new_settings.is_custom:
                    self._set_detail(f"컴퓨터가 바빠서 '{new_settings.preset_label}'로 자동 낮췄어요 (총 {self.pipeline.auto_downgrade_count}회).")
            try:
                self.after(0, _do)
            except Exception:
                pass

        def _on_calibrate(self) -> None:
            pipe = self.pipeline
            if pipe is None or not self.running:
                self._set_detail("캘리브레이션은 송출 중에만 할 수 있어요. 먼저 '송출 시작'을 눌러 주세요.")
                return
            pipe.begin_calibration()
            self._calibration_end_at = time.monotonic() + 1.0
            self.cal_button.configure(state="disabled", text="정면을 바라봐 주세요…")
            self._set_detail("정면 중립 캘리브레이션 중… 1초 동안 정면을 바라봐 주세요.")

        def _finish_calibration(self) -> None:
            pipe = self.pipeline
            self.cal_button.configure(state="normal", text="정면 캘리브레이션 (1초)")
            if pipe is None:
                return
            ok = pipe.end_calibration()
            if ok:
                self.settings.calibration = pipe.calibrator.to_dict()
                self._set_detail("정면 캘리브레이션 완료 — 머리 기준점과 표정 기준값을 저장했어요.")
                try:
                    save_config(self.config_path, self.settings)
                except OSError:
                    pass
            else:
                self._set_detail("캘리브레이션이 안 됐어요 — 얼굴이 잘 보이게 하고 다시 눌러 주세요.")

        def _on_calibrate_reset(self) -> None:
            if self.pipeline is not None:
                self.pipeline.reset_calibration()
            else:
                from tracker_core.calibrator import Calibrator
                self.settings.calibration = Calibrator().to_dict()
            self._set_detail("캘리브레이션을 처음 상태로 되돌렸어요.")

        # --- 2D stage / avatar studio / tools ----------------------------
        def _open_stage(self) -> None:
            from tracker_core.builtin_pngtuber_stage import open_stage_window

            if self.stage_window is not None:
                try:
                    self.stage_window.destroy()
                except Exception:
                    pass
                self.stage_window = None
            try:
                self.stage_window = open_stage_window(
                    self,
                    get_tick=lambda: (self.pipeline.last_tick if self.pipeline is not None else None),
                    image_dir=APP_DIR / "output" / "pngtuber",
                    background=self.settings.stage_background,
                    bounce=self.settings.stage_bounce,
                    on_background_change=lambda key: self._on_stage_bg_changed(key),
                )
                self._set_detail("2D PNGTuber 스테이지를 열었어요. OBS 윈도우 캡처 + 크로마키 필터를 쓰면 돼요.")
            except Exception as exc:
                self._set_detail(f"2D 스테이지를 열지 못했어요: {exc}")

        def _on_stage_bg_changed(self, key: str) -> None:
            self.settings.stage_background = key
            self._syncing = True
            try:
                self.var_stage_bg.set(__import__("tracker_core.builtin_pngtuber_stage", fromlist=["background_label"]).background_label(key))
            finally:
                self._syncing = False

        def _studio_dir(self) -> Path:
            return APP_DIR / "output" / "avatar_studio"

        def _studio_show(self, text: str) -> None:
            self.studio_text = text
            try:
                self.studio_output_label.configure(text=text[:1200])
            except Exception:
                pass

        def _studio_prompts(self) -> None:
            from tracker_core.avatar_studio import generate_prompt_set, write_prompts_only, validate_custom_app_path, get_avatar_app

            cfg = self._avatar_config_from_widgets()
            self.settings.avatar_studio = cfg.to_dict()
            app_info = get_avatar_app(cfg.chosen_app) or {}
            msg = [f"추천 제작 앱: {app_info.get('name', '?')} — {app_info.get('rigging', '')}"]
            if cfg.chosen_app == "custom" and cfg.custom_app_path:
                ok, note = validate_custom_app_path(cfg.custom_app_path)
                msg.append(("저장됨 — " if ok else "경로 확인: ") + note)
            prompt_set = generate_prompt_set(cfg.character_description, cfg.image_scope)
            files = write_prompts_only(prompt_set, self._studio_dir(), cfg.character_description)
            msg.append(f"프롬프트 {len(prompt_set)}종 생성 → {files[0]}")
            self._studio_show("\n".join(msg))
            self._apply_from_widgets()
            try:
                save_config(self.config_path, self.settings)
            except OSError:
                pass

        def _studio_generate(self) -> None:
            from tracker_core.avatar_studio import generate_images, generate_prompt_set

            cfg = self._avatar_config_from_widgets()
            self.settings.avatar_studio = cfg.to_dict()
            if cfg.ai_mode == "prompt_only":
                self._studio_prompts()
                self._studio_show(self.studio_text + "\n(현재 모드는 '프롬프트만'이라 이미지는 만들지 않았어요. 외부 호출 없음.)")
                return
            prompt_set = generate_prompt_set(cfg.character_description, cfg.image_scope)
            self._studio_show("이미지 생성 중… (잠시만 기다려 주세요)")
            self.update_idletasks()
            report = generate_images(prompt_set, cfg, self._studio_dir())
            lines = [f"모드: {report['mode']} · 성공 {len(report['ok'])} / 실패 {len(report['failed'])}"]
            if report.get("error"):
                lines.append(f"오류: {report['error']}")
            if report.get("fallback") == "prompt_only":
                lines.append("이미지를 만들지 못해 프롬프트 파일로 대체했어요(prompts.txt).")
            lines.append(f"저장 폴더: {self._studio_dir()}")
            self._studio_show("\n".join(lines))

        def _studio_pack(self) -> None:
            from tracker_core.avatar_studio import ALL_12_IDS, package_pngtuber_pack

            src = self._studio_dir()
            images = {eid: src / f"{eid}.png" for eid in ALL_12_IDS if (src / f"{eid}.png").is_file()}
            if not images:
                self._studio_show("먼저 이미지 4장(idle_open, blink_closed, talk_open, blink_talk)을 준비해 주세요. (AI 이미지 모드로 생성하거나 직접 넣기)")
                return
            try:
                rep = package_pngtuber_pack(images, APP_DIR / "output" / "pngtuber", name="My PNGTuber", description=self.settings.avatar_studio.get("character_description", ""))
                lines = [f"PNGTuber 팩 생성: {rep['out_dir']} · 스프라이트 {rep['sprite_count']}장 + manifest.json"]
                lines += rep.get("warnings", [])
                self._studio_show("\n".join(lines))
            except ValueError as exc:
                self._studio_show(f"PNGTuber 팩 실패: {exc}")

        def _studio_vrm_check(self) -> None:
            from tracker_core.avatar_studio import inspect_vrm_file, vrm_report_summary

            path = self.var_vrm_path.get().strip().strip('"')
            if not path:
                self._studio_show("VRM 파일 경로(.vrm)를 입력해 주세요.")
                return
            report = inspect_vrm_file(path)
            try:
                (APP_DIR / "logs").mkdir(exist_ok=True)
                (APP_DIR / "logs" / "vrm_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            except OSError:
                pass
            self._studio_show(vrm_report_summary(report))

        def _tool_diagnose(self) -> None:
            from tracker_core.diagnostic_log import write_diagnostic_log

            try:
                path = write_diagnostic_log(APP_DIR / "logs", settings=self.settings, app_version=__version__, base_dir=APP_DIR,
                                            extra_lines=[f"bridge={self.bridge.snapshot() if self.bridge else None}", f"running={self.running}"])
                self.tool_output_label.configure(text=f"진단 로그를 저장했어요(비밀값 가림): {path}")
            except OSError as exc:
                self.tool_output_label.configure(text=f"진단 로그 저장 실패: {exc}")

        def _tool_self_heal(self) -> None:
            from tracker_core.self_heal import apply_fixes, format_checks, format_fix_report, run_checks

            try:
                checks = run_checks(APP_DIR, self.config_path)
                report = apply_fixes(APP_DIR, self.config_path, checks)
                self.tool_output_label.configure(text=(format_checks(checks) + "\n" + format_fix_report(report))[:900])
                if self.cal_button is not None:
                    pass
            except Exception as exc:
                self.tool_output_label.configure(text=f"자동 복구 점검 실패: {exc}")

        def _tool_update_check(self) -> None:
            from tracker_core.safe_updater import format_update_report, update_tracker

            self.tool_output_label.configure(text="업데이트 확인 중…")
            dest = APP_DIR

            def worker():
                rep = update_tracker(dest, dry_run=True, current_version=__version__)
                text = format_update_report(rep)
                try:
                    self.after(0, lambda: self.tool_output_label.configure(text=text))
                except Exception:
                    pass

            threading.Thread(target=worker, name="update-check", daemon=True).start()

        def _on_close(self) -> None:
            try:
                if self.running:
                    self._stop_tracking()
                if self.stage_window is not None:
                    try:
                        self.stage_window.destroy()
                    except Exception:
                        pass
                save_config(self.config_path, self.settings)
            except Exception:
                pass
            self.destroy()

        # --------------------------------------------------------------
        # periodic refresh
        # --------------------------------------------------------------
        def _refresh_status_line(self) -> None:
            text = self.status_text or ""
            color, icon = C["sub"], "●"
            if "못했" in text or "실패" in text or "오류" in text:
                color, icon = C["danger"], "✕"
            elif "재연결" in text or "대기" in text:
                color, icon = C["warn"], "↻"
            elif "연결됨" in text:
                color, icon = C["ok"], "●"
            self.status_line.configure(text=f"{icon} {text}", fg=color)

        def _measure_in_fps(self, pipe: TrackerPipeline, now: float) -> float:
            if self._in_fps_state is None:
                self._in_fps_state = (now, pipe.frames_processed, 0.0)
            t0, n0, fps = self._in_fps_state
            dt = now - t0
            if dt >= 1.0:
                fps = (pipe.frames_processed - n0) / dt
                self._in_fps_state = (now, pipe.frames_processed, fps)
            return fps

        def _refresh(self) -> None:
            try:
                pipe = self.pipeline
                now = time.monotonic()
                if self._details_visible:
                    if pipe is not None and self.running:
                        ticks = pipe.ticks_total
                        dt = now - self._last_tick_time
                        if dt >= 0.5:
                            self.out_fps = (ticks - self._last_tick_count) / dt
                            self._last_tick_count = ticks
                            self._last_tick_time = now
                        self.summary_vars["state"].set(("● " if "연결됨" in self.status_text else "↻ ") + (self.status_text[:10] or "—"))
                        self.summary_vars["fps_in"].set(f"{self._measure_in_fps(pipe, now):.0f}")
                        self.summary_vars["fps_out"].set(f"{self.out_fps:.0f}")
                        self.summary_vars["ms"].set(f"{pipe.avg_ms():.2f}")
                        self.summary_vars["save"].set(f"{pipe.saving_percent:.0f}%")
                        self.summary_vars["emotion"].set((pipe.last_tick.emotion if pipe.last_tick else "—"))
                        self._draw_meter(pipe)
                        if self._calibration_end_at and now >= self._calibration_end_at:
                            self._calibration_end_at = 0.0
                            self._finish_calibration()
                        if self.bridge is not None:
                            snap = self.bridge.snapshot()
                            self.bridge_status_label.configure(text=f"브리지: 127.0.0.1:{snap['port']} · 연결 {snap['clients']} · 보낸 프레임 {snap['frames_sent']}")
                    else:
                        for key in ("state", "fps_in", "fps_out", "ms", "save", "emotion"):
                            self.summary_vars[key].set("■ 중지됨" if key == "state" else "—")
                self._refresh_status_line()
            except Exception:
                pass
            self.after(150, self._refresh)

        def _draw_meter(self, pipe: TrackerPipeline) -> None:
            canvas = self.meter_canvas
            w = max(240, canvas.winfo_width())
            canvas.delete("all")
            tick = pipe.last_tick
            if tick is None:
                return
            bs = tick.blendshapes or {}
            order = ["eyeBlinkLeft", "eyeBlinkRight", "jawOpen", "mouthSmileLeft", "mouthSmileRight", "browInnerUp", "mouthFrownLeft", "mouthFunnel"]
            names = [n for n in order if n in bs] or list(bs.keys())[:8]
            korean = {
                "eyeBlinkLeft": "눈 감음 L", "eyeBlinkRight": "눈 감음 R", "jawOpen": "입 벌림",
                "mouthSmileLeft": "미소 L", "mouthSmileRight": "미소 R", "browInnerUp": "눈썹 올림",
                "mouthFrownLeft": "찡그림 L", "mouthFunnel": "입 오므림",
            }
            row_h = 15
            for i, n in enumerate(names):
                y = 2 + i * row_h
                canvas.create_text(78, y + 6, text=korean.get(n, n), anchor="e", fill=C["sub"], font=_font(8))
                canvas.create_rectangle(84, y, w - 44, y + 11, fill=C["inset"], outline=C["hair"])
                v = max(0.0, min(1.0, float(bs.get(n, 0.0))))
                if v > 0:
                    canvas.create_rectangle(84, y, 84 + int((w - 44 - 84) * v), y + 11, fill=C["accent"], outline="")
                canvas.create_text(w - 24, y + 6, text=f"{v:.2f}", anchor="e", fill=C["text"], font=_font(8))

    app = TrackerApp()
    app.mainloop()
    return 0


# ===========================================================================
# main
# ===========================================================================
def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="VTuber Face Tracker PC — 실시간 경량 얼굴 트래커")
    p.add_argument("--config", default=None, help="config.json 경로 (기본: app.py 옆 config.json)")
    p.add_argument("--preset", default=None, choices=["low", "standard", "high"], help="시작 프리셋")
    p.add_argument("--engine", default=None, choices=["mediapipe", "gnm", "mock"], help="엔진 강제 선택")
    p.add_argument("--mock", action="store_true", help="모의(Mock) 엔진 사용 (카메라/모델 불필요)")
    p.add_argument("--headless", action="store_true", help="GUI 없이 콘솔 모드로 실행")
    p.add_argument("--self-test", action="store_true", help="헤드리스 모의 60프레임 자체 테스트 후 종료")
    p.add_argument("--seconds", type=float, default=0.0, help="--headless 실행 시간(초). 0이면 무한")
    p.add_argument("--list-cameras", action="store_true", help="사용 가능한 카메라 번호 출력 후 종료")
    p.add_argument("--json", action="store_true", help="--self-test 결과를 JSON으로도 출력")
    p.add_argument("--diagnose", action="store_true", help="비밀값 마스킹 진단 로그 생성 후 종료")
    p.add_argument("--self-heal", action="store_true", help="수동 복구 점검·복구 실행 후 종료")
    p.add_argument("--update-check", action="store_true", help="안전 업데이터 dry-run 후 종료")
    p.add_argument("--update-apply", action="store_true", help="안전 업데이터로 실제 업데이트 적용 후 종료 (보호 경로 제외)")
    return p


def main(argv=None) -> int:
    args = build_arg_parser().parse_args(argv)
    if args.list_cameras:
        return cmd_list_cameras()

    config_path = Path(args.config) if args.config else default_config_path(APP_DIR)
    settings, warnings = load_config(config_path)
    for w in warnings:
        print(f"[설정] {w}")
    if args.preset:
        settings.apply_preset(args.preset)
    if args.engine:
        settings.engine = args.engine
    if args.mock:
        settings.engine = "mock"

    if args.diagnose:
        return cmd_diagnose(settings)
    if args.self_heal:
        return cmd_self_heal(config_path)
    if args.update_check:
        return cmd_update_check(settings)
    if args.update_apply:
        return cmd_update_apply(settings)
    if args.self_test:
        return cmd_self_test(args, settings)
    if args.headless:
        return cmd_headless(args, settings)
    return run_gui(args, settings, config_path)


if __name__ == "__main__":
    sys.exit(main())
