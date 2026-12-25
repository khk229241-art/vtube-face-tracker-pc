"""기본 실시간 경량 엔진 — MediaPipe Face Landmarker (CPU) + 웹캠 재연결/백오프.

* `mediapipe` / `opencv-python` / `numpy`는 **지연 import** 한다(없어도 모듈
  로드·단위 테스트는 가능).
* 얼굴 52개 ARKit 블렌드셰이프 + facial transformation matrix → 오일러(yaw/pitch/roll).
* `CaptureService`: 웹캠 읽기 실패·USB 뽑힘·정지 프레임에도 예외로 죽지 않고
  지수 백오프(0.5s → 최대 5s)로 재연결한다.
"""

from __future__ import annotations

import math
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional

from .openxr_arkit_mapper import ARKIT_52, ARKIT_SET
from .pose_math import euler_from_matrix, is_finite_number


class EngineUnavailable(RuntimeError):
    """엔진을 로드할 수 없을 때(패키지/모델 파일 없음 등) 명확한 안내 메시지."""


@dataclass
class FaceResult:
    found: bool = False
    blendshapes: Dict[str, float] = field(default_factory=dict)  # ARKit 52
    head_yaw: float = 0.0      # degrees
    head_pitch: float = 0.0
    head_roll: float = 0.0
    landmarks_729: Optional[list] = None  # GNM 어댑터 등 확장용
    note: str = ""


class BaseEngine:
    name = "base"

    def load(self) -> None:  # pragma: no cover - interface
        pass

    def process(self, frame, timestamp_ms: int) -> FaceResult:  # pragma: no cover
        raise NotImplementedError

    def close(self) -> None:  # pragma: no cover - interface
        pass


# ---------------------------------------------------------------------------
# Mock engine (no camera / no model; deterministic animation of timestamp_ms)
# ---------------------------------------------------------------------------
class MockEngine(BaseEngine):
    """헤드리스 자체 테스트·GUI 데모용 모의 엔진 (실제 추론 아님)."""

    name = "mock"

    def __init__(self, width: int = 480, height: int = 360, fps: int = 30) -> None:
        self.width = int(width)
        self.height = int(height)
        self.fps = int(fps)

    def load(self) -> None:
        return

    def process(self, frame, timestamp_ms: int) -> FaceResult:
        t = float(timestamp_ms) / 1000.0

        def pulse(period: float, phase: float = 0.0) -> float:
            return 0.5 + 0.5 * math.sin(2.0 * math.pi * (t / period) + phase)

        # eye blink: ~0.12s closed every 2.5s
        phase = t % 2.5
        blink = 1.0 if (phase < 0.06 or 0.30 <= phase < 0.36) else 0.0
        jaw = 0.55 * pulse(0.9) * (0.4 + 0.6 * pulse(2.7))
        smile = 0.35 + 0.35 * pulse(3.3, 0.6)
        bs: Dict[str, float] = {name: 0.0 for name in ARKIT_52}
        bs.update(
            {
                "eyeBlinkLeft": blink,
                "eyeBlinkRight": blink,
                "eyeSquintLeft": 0.15 * pulse(4.0),
                "eyeSquintRight": 0.15 * pulse(4.0),
                "eyeWideLeft": 0.2 * pulse(2.2, 1.0),
                "eyeWideRight": 0.2 * pulse(2.2, 1.0),
                "eyeLookUpLeft": 0.3 * pulse(5.0, 0.3),
                "eyeLookUpRight": 0.3 * pulse(5.0, 0.3),
                "eyeLookDownLeft": 0.2 * pulse(5.0, 2.3),
                "eyeLookDownRight": 0.2 * pulse(5.0, 2.3),
                "eyeLookInLeft": 0.25 * pulse(6.0, 0.5),
                "eyeLookOutRight": 0.25 * pulse(6.0, 0.5),
                "jawOpen": max(0.0, min(1.0, jaw)),
                "mouthSmileLeft": max(0.0, min(1.0, smile)),
                "mouthSmileRight": max(0.0, min(1.0, smile)),
                "mouthFrownLeft": 0.15 * pulse(6.0, 3.0),
                "mouthFrownRight": 0.15 * pulse(6.0, 3.0),
                "mouthFunnel": 0.25 * pulse(4.2, 1.4),
                "mouthPucker": 0.25 * pulse(4.2, 3.0),
                "browInnerUp": 0.3 + 0.3 * pulse(3.8),
                "browDownLeft": 0.25 * pulse(5.2, 2.4),
                "browDownRight": 0.25 * pulse(5.2, 2.4),
                "browOuterUpLeft": 0.2 * pulse(4.6, 0.9),
                "browOuterUpRight": 0.2 * pulse(4.6, 0.9),
                "cheekPuff": 0.2 * pulse(5.5, 1.7),
                "cheekSquintLeft": 0.3 * smile,
                "cheekSquintRight": 0.3 * smile,
                "noseSneerLeft": 0.1 * pulse(7.0),
                "noseSneerRight": 0.1 * pulse(7.0),
                "tongueOut": 0.1 * pulse(8.0, 2.0),
            }
        )
        yaw = 22.0 * math.sin(2.0 * math.pi * t / 4.0)
        pitch = 8.0 * math.sin(2.0 * math.pi * t / 3.1 + 0.7)
        roll = 6.0 * math.sin(2.0 * math.pi * t / 5.3 + 1.9)
        return FaceResult(found=True, blendshapes=bs, head_yaw=yaw, head_pitch=pitch, head_roll=roll)


# ---------------------------------------------------------------------------
# Camera stream
# ---------------------------------------------------------------------------
class CameraStream:
    """cv2.VideoCapture 래퍼. 열기 실패 시 예외 대신 False."""

    def __init__(self, index: int = 0, width: int = 480, height: int = 360, fps: int = 30, backend: Optional[int] = None) -> None:
        self.index = int(index)
        self.width = int(width)
        self.height = int(height)
        self.fps = int(fps)
        self.backend = backend
        self._cap = None

    def open(self) -> bool:
        try:
            import cv2  # lazy
        except Exception as exc:
            raise EngineUnavailable(
                "opencv-python이 설치되어 있지 않습니다. run_tracker.bat을 다시 실행해 설치하세요. "
                f"({exc})"
            )
        self.close()
        backend = self.backend
        if backend is None:
            backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        cap = None
        try:
            cap = cv2.VideoCapture(self.index, backend)
            if not cap.isOpened() and backend != cv2.CAP_ANY:
                cap.release()
                cap = cv2.VideoCapture(self.index, cv2.CAP_ANY)
        except Exception:
            cap = None
        if cap is None or not cap.isOpened():
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass
            self._cap = None
            return False
        try:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, float(self.width))
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, float(self.height))
            cap.set(cv2.CAP_PROP_FPS, float(self.fps))
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:
            pass
        self._cap = cap
        return True

    def read(self):
        """Return (ok, frame_bgr). Never raises."""
        cap = self._cap
        if cap is None:
            return False, None
        try:
            ok, frame = cap.read()
        except Exception:
            return False, None
        if not ok or frame is None:
            return False, None
        return True, frame

    def close(self) -> None:
        cap = self._cap
        self._cap = None
        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass


class CaptureService:
    """웹캠 캡처 + 자동 재연결(지수 백오프) 루프.

    `on_frame(frame_bgr, timestamp_ms)` 콜백을 스레드에서 호출한다.
    프레임 읽기 실패·동일 프레임 정지(>2초)·예외 모두 재연결로 이어진다.
    """

    def __init__(
        self,
        camera_index: int = 0,
        width: int = 480,
        height: int = 360,
        fps: int = 30,
        on_frame: Optional[Callable[[object, int], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        opener: Optional[Callable[[], CameraStream]] = None,
        stop_event: Optional[threading.Event] = None,
        stale_frame_s: float = 2.0,
        max_backoff_s: float = 5.0,
        base_backoff_s: float = 0.5,
    ) -> None:
        self.camera_index = int(camera_index)
        self.width = int(width)
        self.height = int(height)
        self.fps = int(fps)
        self.on_frame = on_frame
        self.on_status = on_status
        self._opener = opener
        self._stop = stop_event or threading.Event()
        self.stale_frame_s = float(stale_frame_s)
        self.max_backoff_s = float(max_backoff_s)
        self.base_backoff_s = float(base_backoff_s)
        self.frames = 0
        self.drops = 0
        self.reconnects = 0
        self.state = "중지됨"
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def _set_state(self, text: str) -> None:
        self.state = text
        cb = self.on_status
        if cb is not None:
            try:
                cb(text)
            except Exception:
                pass

    def _make_stream(self) -> CameraStream:
        if self._opener is not None:
            return self._opener()  # type: ignore[return-value]
        return CameraStream(self.camera_index, self.width, self.height, self.fps)

    def update_target(self, width: Optional[int] = None, height: Optional[int] = None, fps: Optional[int] = None) -> None:
        with self._lock:
            if width:
                self.width = int(width)
            if height:
                self.height = int(height)
            if fps:
                self.fps = int(fps)

    def request_stop(self) -> None:
        self._stop.set()

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self.run, name="camera-capture", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        t = self._thread
        if t is not None and t.is_alive():
            t.join(timeout=timeout)
        self._thread = None
        self._set_state("중지됨")

    def run(self) -> None:
        """Blocking capture loop (tests may call this directly with stop_event)."""
        backoff = self.base_backoff_s
        attempt = 0
        stream: Optional[CameraStream] = None
        try:
            while not self._stop.is_set():
                if stream is None:
                    stream = self._make_stream()
                    try:
                        ok = stream.open()
                    except Exception as exc:  # EngineUnavailable 등
                        self._set_state(f"카메라 오류: {exc}")
                        ok = False
                    if not ok:
                        attempt += 1
                        wait_s = min(self.max_backoff_s, backoff * (2 ** (attempt - 1)))
                        self._set_state(f"카메라 연결 대기… {wait_s:.1f}초 후 재시도 ({attempt}회)")
                        self.drops += 1
                        self._stop.wait(wait_s)
                        try:
                            stream.close()
                        except Exception:
                            pass
                        stream = None
                        continue
                    backoff = self.base_backoff_s
                    attempt = 0
                    self._set_state("연결됨")
                ok, frame = stream.read()
                now = time.monotonic()
                if not ok or frame is None:
                    self.drops += 1
                    self.reconnects += 1
                    self._set_state("프레임 없음 — 카메라 재연결 중…")
                    try:
                        stream.close()
                    except Exception:
                        pass
                    stream = None
                    self._stop.wait(min(self.max_backoff_s, backoff))
                    backoff = min(self.max_backoff_s, backoff * 2.0)
                    continue
                self.frames += 1
                if self.on_frame is not None:
                    try:
                        self.on_frame(frame, int(now * 1000))
                    except Exception:
                        # 추론/파이프라인 예외가 캡처 루프를 죽이지 않게 한다
                        self.drops += 1
                # 목표 FPS에 맞춘 페이스 제어는 상위에서 처리(엔진 처리 시간이 더 길면 그대로 진행)
        finally:
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass


# ---------------------------------------------------------------------------
# MediaPipe Face Landmarker engine
# ---------------------------------------------------------------------------
class MediaPipeEngine(BaseEngine):
    """MediaPipe Face Landmarker (tasks API, VIDEO 모드, CPU)."""

    name = "MediaPipe Face Landmarker"

    def __init__(
        self,
        model_path: str = "models/face_landmarker.task",
        min_face_detection_confidence: float = 0.5,
        min_face_presence_confidence: float = 0.5,
        min_tracking_confidence: float = 0.5,
        head_signs: Optional[Dict[str, float]] = None,
    ) -> None:
        self.model_path = str(model_path)
        self.min_face_detection_confidence = float(min_face_detection_confidence)
        self.min_face_presence_confidence = float(min_face_presence_confidence)
        self.min_tracking_confidence = float(min_tracking_confidence)
        signs = head_signs or {}
        self.sign_yaw = -1.0 if float(signs.get("yaw", 1.0)) < 0 else 1.0
        self.sign_pitch = -1.0 if float(signs.get("pitch", 1.0)) < 0 else 1.0
        self.sign_roll = -1.0 if float(signs.get("roll", 1.0)) < 0 else 1.0
        self._landmarker = None
        self._mp = None
        self._last_ts = 0
        self._np = None

    def load(self) -> None:
        try:
            import numpy as np  # noqa: F401
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision
        except Exception as exc:
            raise EngineUnavailable(
                "mediapipe가 설치되어 있지 않습니다. `run_tracker.bat`을 실행해 requirements.txt를 "
                f"설치하거나 `.venv\\Scripts\\pip install mediapipe`를 실행하세요. ({exc})"
            )
        import os

        if not os.path.isfile(self.model_path):
            raise EngineUnavailable(
                f"MediaPipe 모델 파일이 없습니다: {self.model_path}\n"
                "`download_models.bat`을 실행하거나 아래 URL에서 받아 models\\face_landmarker.task 로 저장하세요:\n"
                "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
            )
        self._np = np
        self._mp = mp
        options = vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=self.model_path),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            output_face_blendshapes=True,
            output_facial_transformation_matrixes=True,
            min_face_detection_confidence=self.min_face_detection_confidence,
            min_face_presence_confidence=self.min_face_presence_confidence,
            min_tracking_confidence=self.min_tracking_confidence,
        )
        self._landmarker = vision.FaceLandmarker.create_from_options(options)
        self._last_ts = 0

    def close(self) -> None:
        lm = self._landmarker
        self._landmarker = None
        if lm is not None:
            try:
                lm.close()
            except Exception:
                pass

    def process(self, frame, timestamp_ms: int) -> FaceResult:
        if self._landmarker is None:
            raise EngineUnavailable("MediaPipeEngine.load()를 먼저 호출하세요")
        np = self._np
        mp = self._mp
        try:
            if frame is None:
                return FaceResult(found=False)
            rgb = np.ascontiguousarray(frame[:, :, ::-1])  # BGR -> RGB
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            ts = int(timestamp_ms)
            if ts <= self._last_ts:
                ts = self._last_ts + 1
            self._last_ts = ts
            result = self._landmarker.detect_for_video(image, ts)
        except Exception as exc:
            return FaceResult(found=False, note=f"MediaPipe 처리 오류: {type(exc).__name__}")

        blendshape_lists = getattr(result, "face_blendshapes", None) or []
        if not blendshape_lists:
            return FaceResult(found=False)
        bs: Dict[str, float] = {name: 0.0 for name in ARKIT_52}
        for cat in blendshape_lists[0]:
            name = getattr(cat, "category_name", None)
            if name in ARKIT_SET:
                score = getattr(cat, "score", 0.0)
                if is_finite_number(score):
                    bs[name] = max(0.0, min(1.0, float(score)))

        yaw = pitch = roll = 0.0
        mats = getattr(result, "facial_transformation_matrixes", None)
        if mats:
            try:
                m = np.asarray(mats[0], dtype=float).reshape(4, 4)
                yaw, pitch, roll = euler_from_matrix(m[:3, :3].tolist())
            except Exception:
                yaw = pitch = roll = 0.0
        return FaceResult(
            found=True,
            blendshapes=bs,
            head_yaw=yaw * self.sign_yaw,
            head_pitch=pitch * self.sign_pitch,
            head_roll=roll * self.sign_roll,
        )
