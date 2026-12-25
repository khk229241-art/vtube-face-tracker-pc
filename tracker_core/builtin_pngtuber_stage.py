"""내장 초경량 2D PNGTuber 스테이지 (tkinter) — veadotube mini 없이 앱 하나로 표시.

* 12종 스프라이트(`idle_open`, `blink_closed`, `talk_open`, `blink_talk` + 세부 감정 8종)를
  실시간 트래킹 상태(깜빡임 · 입 열림 · 9감정)에 맞춰 즉시 전환한다.
* 배경: 크로마키 녹색(#00FF00) / 파랑(#0000FF) / 다크(#111827) — OBS 윈도우 캡처 호환.
* 이미지가 없으면 내장 Canvas 벡터 캐릭터로 즉시 동작한다.
* tkinter는 창을 열 때만 import 하므로 이 모듈의 순수 로직은 헤드리스에서도 테스트된다.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple, Union

from .emotion_engine import EMOTIONS, SPRITE_KEYS_12, EmotionEngine

STAGE_BACKGROUNDS: Dict[str, Tuple[str, str]] = {
    "chroma_green": ("#00FF00", "크로마키 녹색 (#00FF00)"),
    "chroma_blue": ("#0000FF", "크로마키 파랑 (#0000FF)"),
    "dark": ("#111827", "다크 (#111827)"),
}
DEFAULT_BACKGROUND = "chroma_green"
STAGE_BG_KEYS = ("chroma_green", "chroma_blue", "dark")


def background_color(key: str) -> str:
    return STAGE_BACKGROUNDS.get(str(key), STAGE_BACKGROUNDS[DEFAULT_BACKGROUND])[0]


def background_label(key: str) -> str:
    return STAGE_BACKGROUNDS.get(str(key), STAGE_BACKGROUNDS[DEFAULT_BACKGROUND])[1]


def resolve_sprite_key(tick: Any) -> str:
    """TickOutput/dict → PNGTuber 12종 스프라이트 키.

    `sprite_key`가 유효하면 그대로 사용하고, 없으면 감정+블렌드셰이프로 계산한다.
    얼굴이 없으면 `idle_open`.
    """
    if tick is None:
        return "idle_open"
    if isinstance(tick, Mapping):
        found = tick.get("found", tick.get("face_found", True))
        sprite = tick.get("sprite_key")
        blends = tick.get("blendshapes") or {}
        emotion = str(tick.get("emotion", "neutral"))
    else:
        found = getattr(tick, "face_found", True)
        sprite = getattr(tick, "sprite_key", None)
        blends = getattr(tick, "blendshapes", {}) or {}
        emotion = str(getattr(tick, "emotion", "neutral"))
    if not found:
        return "idle_open"
    if isinstance(sprite, str) and sprite in SPRITE_KEYS_12:
        return sprite
    if emotion not in EMOTIONS:
        emotion = "neutral"
    jaw = 0.0
    try:
        jaw = float(blends.get("jawOpen", 0.0))
    except (TypeError, ValueError):
        jaw = 0.0
    both_closed = False
    try:
        both_closed = min(float(blends.get("eyeBlinkLeft", 0.0)), float(blends.get("eyeBlinkRight", 0.0))) >= 0.6
    except (TypeError, ValueError):
        both_closed = False
    return EmotionEngine.sprite_key_for(emotion, talking=jaw >= 0.25, both_closed=both_closed)


def compute_bounce_offset(
    t_sec: float,
    emotion: str = "neutral",
    talking: bool = False,
    enabled: bool = True,
    amplitude_px: float = 10.0,
) -> float:
    """말하기/감정 바운스 오프셋(px, 위로 뜨는 양수)."""
    if not enabled:
        return 0.0
    try:
        t = float(t_sec)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(t):
        return 0.0
    if talking:
        return abs(math.sin(2.0 * math.pi * 3.0 * t)) * amplitude_px
    if emotion not in ("neutral", "", None):
        return abs(math.sin(2.0 * math.pi * 1.4 * t)) * amplitude_px * 0.6
    return 0.0


class SpriteLibrary:
    """폴더에서 `<key>.png` 12종 스프라이트를 찾는다 (Tk 없이도 동작)."""

    def __init__(self, image_dir: Optional[Union[str, Path]] = None) -> None:
        self.image_dir = Path(image_dir) if image_dir else None
        self.files: Dict[str, Path] = {}
        self.scan()

    def scan(self) -> Dict[str, Path]:
        self.files = {}
        d = self.image_dir
        if d is not None and d.is_dir():
            for key in SPRITE_KEYS_12:
                p = d / f"{key}.png"
                if p.is_file() and p.stat().st_size > 8:
                    self.files[key] = p
        return dict(self.files)

    def missing(self) -> List[str]:
        return [k for k in SPRITE_KEYS_12 if k not in self.files]

    @property
    def has_images(self) -> bool:
        return len(self.files) > 0


def _hex_to_rgb(color: str) -> Tuple[int, int, int]:
    c = color.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def _mix(c1: Tuple[int, int, int], c2: Tuple[int, int, int], k: float) -> Tuple[int, int, int]:
    k = max(0.0, min(1.0, k))
    return tuple(int(round(a + (b - a) * k)) for a, b in zip(c1, c2))  # type: ignore[return-value]


def vector_character_shapes(sprite_key: str, width: int = 420, height: int = 420) -> Dict[str, Any]:
    """이미지가 없을 때 그릴 기본 벡터 캐릭터의 도형 파라미터 (순수 계산 · 테스트 대상)."""
    key = sprite_key if sprite_key in SPRITE_KEYS_12 else "idle_open"
    cx = width / 2.0
    head_r = min(width, height) * 0.24
    cy = height * 0.50
    face_color = (255, 224, 200)
    hair_color = (64, 110, 200)
    accent = (4, 120, 87)
    wink_l = key == "wink_left"
    wink_r = key == "wink_right"
    both_closed = key in ("blink_closed", "blink_talk")
    # 눈: open / closed / sleepy(반쯤)
    if both_closed or wink_l:
        left_eye = "closed"
    elif key == "sleepy":
        left_eye = "half"
    else:
        left_eye = "open"
    if both_closed or wink_r:
        right_eye = "closed"
    elif key == "sleepy":
        right_eye = "half"
    else:
        right_eye = "open"
    mouth = {
        "idle_open": "smile",
        "blink_closed": "smile",
        "talk_open": "open",
        "blink_talk": "open",
        "happy": "big_smile",
        "sad": "frown",
        "angry": "frown",
        "surprised": "o",
        "shy": "small_smile",
        "sleepy": "small_o",
        "wink_left": "smile",
        "wink_right": "smile",
    }.get(key, "smile")
    cheeks = key in ("happy", "shy")
    tears = key == "sad"
    brow_angle = {"angry": 1, "sad": -1, "surprised": 0}.get(key, 0)
    brow_raise = key in ("surprised",)
    return {
        "key": key,
        "cx": cx, "cy": cy, "head_r": head_r,
        "face_color": face_color, "hair_color": hair_color, "accent": accent,
        "left_eye": left_eye, "right_eye": right_eye, "mouth": mouth,
        "cheeks": cheeks, "tears": tears, "brow_angle": brow_angle, "brow_raise": brow_raise,
        "blush": (255, 150, 160) if cheeks else None,
    }


def open_stage_window(
    parent,
    get_tick: Callable[[], Any],
    image_dir: Optional[Any] = None,
    background: str = DEFAULT_BACKGROUND,
    bounce: bool = True,
    on_background_change: Optional[Callable[[str], None]] = None,
):
    """tkinter Toplevel 창을 열어 PNGTuber 스테이지를 표시한다."""
    import tkinter as tk

    class PngtuberStageWindow(tk.Toplevel):
        def __init__(self) -> None:
            super().__init__(parent)
            self.title("PNGTuber 2D 스테이지 — OBS 크로마키용")
            self.geometry("440x520")
            self.minsize(320, 360)
            self.library = SpriteLibrary(image_dir)
            self._bg_key = background if background in STAGE_BG_KEYS else DEFAULT_BACKGROUND
            self._bounce = bool(bounce)
            self._photos: Dict[str, Any] = {}
            self._current_key = "idle_open"
            self._img_item = None
            self._vh_item = None
            self._show_controls = True

            self.controls = tk.Frame(self, bg="#0F172A")
            self.controls.pack(fill="x")
            tk.Label(self.controls, text="배경", bg="#0F172A", fg="#FFFFFF", font=("Malgun Gothic", 9)).pack(side="left", padx=(8, 4), pady=6)
            self._bg_var = tk.StringVar(value=background_label(self._bg_key))
            menu = tk.OptionMenu(self.controls, self._bg_var, *[v[1] for v in STAGE_BACKGROUNDS.values()], command=self._on_bg_menu)
            menu.configure(bg="#FFFFFF", fg="#0F1720", relief="flat", highlightthickness=0)
            menu.pack(side="left")
            self._bounce_var = tk.BooleanVar(value=self._bounce)
            tk.Checkbutton(
                self.controls, text="바운스", variable=self._bounce_var, command=self._on_bounce,
                bg="#0F172A", fg="#FFFFFF", selectcolor="#0F172A", activebackground="#0F172A", activeforeground="#FFFFFF", highlightthickness=0,
            ).pack(side="left", padx=8)
            tk.Button(self.controls, text="조작 숨기기 (H)", command=self._toggle_controls, bg="#FFFFFF", fg="#0F1720", relief="flat").pack(side="right", padx=8, pady=4)

            self.canvas = tk.Canvas(self, width=420, height=440, bg=background_color(self._bg_key), highlightthickness=0)
            self.canvas.pack(fill="both", expand=True)
            self.bind("<KeyPress-h>", lambda _e: self._toggle_controls())
            self.bind("<KeyPress-H>", lambda _e: self._toggle_controls())
            self._load_photos()
            self._render("idle_open", 0.0, True)
            self.after(33, self._tick)

        def _on_bg_menu(self, label: str) -> None:
            for key, (_color, lab) in STAGE_BACKGROUNDS.items():
                if lab == label:
                    self.set_background(key)
                    break

        def set_background(self, key: str) -> None:
            if key not in STAGE_BG_KEYS:
                return
            self._bg_key = key
            self.canvas.configure(bg=background_color(key))
            if on_background_change is not None:
                try:
                    on_background_change(key)
                except Exception:
                    pass

        def _on_bounce(self) -> None:
            self._bounce = bool(self._bounce_var.get())

        def _toggle_controls(self) -> None:
            self._show_controls = not self._show_controls
            if self._show_controls:
                self.controls.pack(fill="x", before=self.canvas)
            else:
                self.controls.pack_forget()

        def _load_photos(self) -> None:
            self._photos = {}
            for key, path in self.library.files.items():
                try:
                    self._photos[key] = tk.PhotoImage(file=str(path))
                except Exception:
                    continue

        def _draw_vector(self, key: str, w: int, h: int) -> None:
            shapes = vector_character_shapes(key, w, h)
            cx, cy, r = shapes["cx"], shapes["cy"], shapes["head_r"]
            self.canvas.create_oval(cx - r, cy - r, cx + r, cy + r, fill=shapes["face_color"], outline="#334155", width=2)
            self.canvas.create_arc(cx - r * 1.08, cy - r * 1.25, cx + r * 1.08, cy + r * 0.2, start=0, extent=180, fill=shapes["hair_color"], outline="")
            self._draw_eye(cx - r * 0.42, cy - r * 0.1, shapes["left_eye"], r * 0.16)
            self._draw_eye(cx + r * 0.42, cy - r * 0.1, shapes["right_eye"], r * 0.16)
            mouth = shapes["mouth"]
            my = cy + r * 0.42
            if mouth in ("smile", "small_smile"):
                span = r * (0.36 if mouth == "smile" else 0.22)
                self.canvas.create_arc(cx - span, my - span * 0.7, cx + span, my + span * 0.7, start=200, extent=140, style="arc", outline="#7C2D12", width=3)
            elif mouth == "big_smile":
                span = r * 0.44
                self.canvas.create_arc(cx - span, my - span, cx + span, my + span, start=180, extent=180, style="chord", fill="#9F1239", outline="#7C2D12", width=2)
            elif mouth == "frown":
                span = r * 0.32
                self.canvas.create_arc(cx - span, my, cx + span, my + span * 1.6, start=20, extent=140, style="arc", outline="#7C2D12", width=3)
            elif mouth == "open":
                self.canvas.create_oval(cx - r * 0.2, my - r * 0.16, cx + r * 0.2, my + r * 0.24, fill="#9F1239", outline="#7C2D12", width=2)
            elif mouth in ("o", "small_o"):
                rr = r * (0.16 if mouth == "o" else 0.09)
                self.canvas.create_oval(cx - rr, my - rr, cx + rr, my + rr, fill="#9F1239", outline="#7C2D12", width=2)
            if shapes["cheeks"]:
                for sx in (-1, 1):
                    self.canvas.create_oval(cx + sx * r * 0.62 - r * 0.14, cy + r * 0.16, cx + sx * r * 0.62 + r * 0.14, cy + r * 0.36, fill="#FDA4AF", outline="")
            if shapes["tears"]:
                for sx in (-1, 1):
                    self.canvas.create_oval(cx + sx * r * 0.42 - 4, cy + r * 0.06, cx + sx * r * 0.42 + 4, cy + r * 0.06 + 14, fill="#38BDF8", outline="")
            # 입 아래 이름표(디버그용 최소)
            self.canvas.create_text(cx, h - 16, text=key, fill="#FFFFFF", font=("Consolas", 9))

        def _draw_eye(self, ex: float, ey: float, mode: str, rr: float) -> None:
            if mode == "closed":
                self.canvas.create_line(ex - rr, ey, ex + rr, ey, fill="#1E293B", width=4)
            elif mode == "half":
                self.canvas.create_arc(ex - rr, ey - rr * 0.6, ex + rr, ey + rr * 0.6, start=180, extent=180, style="chord", fill="#1E293B", outline="")
            else:
                self.canvas.create_oval(ex - rr, ey - rr * 1.2, ex + rr, ey + rr * 1.2, fill="#1E293B", outline="")
                self.canvas.create_oval(ex - rr * 0.35, ey - rr * 0.75, ex + rr * 0.15, ey - rr * 0.25, fill="#FFFFFF", outline="")

        def _render(self, key: str, bounce_px: float, talking: bool) -> None:
            w = max(220, self.canvas.winfo_width() if self.canvas.winfo_width() > 1 else 420)
            h = max(220, self.canvas.winfo_height() if self.canvas.winfo_height() > 1 else 440)
            self.canvas.delete("all")
            if key in self._photos and self._photos[key] is not None:
                self.canvas.create_image(w / 2, h - 8 + 0, image=self._photos[key], anchor="s")
                # Tk PhotoImage는 확대/축소가 제한적이므로 원본 크기 그대로 하단 중앙 배치
            else:
                self._draw_vector(key, w, h)
            self._current_key = key

        def _tick(self) -> None:
            try:
                tick = get_tick() if get_tick is not None else None
                key = resolve_sprite_key(tick)
                emotion = getattr(tick, "emotion", "neutral") if tick is not None else "neutral"
                blends = getattr(tick, "blendshapes", {}) if tick is not None else {}
                talking = float(blends.get("jawOpen", 0.0)) >= 0.25 if blends else False
                if key != self._current_key:
                    self._render(key, 0.0, talking)
                _ = compute_bounce_offset(_now(), emotion, talking, self._bounce)
            except Exception:
                pass
            try:
                if self.winfo_exists():
                    self.after(33, self._tick)
            except Exception:
                pass

    return PngtuberStageWindow()


def _now() -> float:
    import time
    return time.monotonic()
