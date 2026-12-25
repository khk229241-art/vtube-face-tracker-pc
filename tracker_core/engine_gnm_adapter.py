"""선택형 확장 어댑터: google/GNM `GLR edge_xxs` (LiteRT/TFLite) 729 랜드마크.

정직성 원칙
-----------
* 이 모델은 **729개 2D 랜드마크(+분산)** 만 출력한다. 68개 OpenXR 블렌드셰이프는
  GNM 전체 파이프라인(GMR ViT-Large + JAX Fitter + OpenXR Expression Mapper)의
  출력이므로, 이 어댑터는 **블렌드셰이프를 만들어내지 않는다**(가짜 추론 금지).
* 모델 파일(`model.tflite`) 또는 LiteRT 런타임(`ai-edge-litert` / `tflite-runtime`)이
  없으면 로드하지 않고 공식 다운로드 경로를 안내한다.

공식 출처
---------
* 문서: https://google.github.io/GNM/prediction/
* 소스: https://github.com/google/GNM  (Apache-2.0)
* 가중치(Hugging Face): https://huggingface.co/google/glr-v4/resolve/main/v4_0/tflite/glr_head_small/model.tflite
                       https://huggingface.co/google/glr-v4/resolve/main/v4_0/tflite/glr_head_small/metadata.json
* Kaggle: google/glr-v4/tfLite/glr_head_small_v4_0
입력 `[1, 448, 448, 3] uint8 RGB` · 출력 `landmarks_pixel [1,729,2] float32`,
`landmarks_variances [1,729,1] float32` (모델 카드 glr_head_v4_0.md 기준).
"""

from __future__ import annotations

import json
import os
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

from .engine_mediapipe import BaseEngine, EngineUnavailable, FaceResult

GNM_HF_REPO = "google/glr-v4"
GNM_EDGE_XXS_SUBDIR = "v4_0/tflite/glr_head_small"
GNM_EDGE_XXS_MODEL_URL = (
    "https://huggingface.co/google/glr-v4/resolve/main/v4_0/tflite/glr_head_small/model.tflite"
)
GNM_EDGE_XXS_METADATA_URL = (
    "https://huggingface.co/google/glr-v4/resolve/main/v4_0/tflite/glr_head_small/metadata.json"
)
GNM_DOCS_URL = "https://google.github.io/GNM/prediction/"
GNM_GITHUB_URL = "https://github.com/google/GNM"
GNM_KAGGLE_HANDLE = "google/glr-v4/tfLite/glr_head_small_v4_0"

ROI_SIZE = 448
_MEAN_LANDMARKS = 729
_RUNTIME_MODULES = (
    ("ai_edge_litert.interpreter", "Interpreter"),
    ("tflite_runtime.interpreter", "Interpreter"),
    ("tensorflow.lite", "Interpreter"),
)


def _find_runtime():
    """Return (module_label, InterpreterClass) or (None, None)."""
    import importlib

    for mod_name, cls_name in _RUNTIME_MODULES:
        try:
            mod = importlib.import_module(mod_name)
            cls = getattr(mod, cls_name, None)
            if cls is not None:
                return mod_name, cls
        except Exception:
            continue
    return None, None


def gnm_status(model_path: str, metadata_path: Optional[str] = None) -> Dict[str, object]:
    mod_name, _ = _find_runtime()
    status: Dict[str, object] = {
        "model_path": str(model_path),
        "model_exists": os.path.isfile(str(model_path)),
        "metadata_path": str(metadata_path) if metadata_path else None,
        "metadata_exists": bool(metadata_path) and os.path.isfile(str(metadata_path)),
        "runtime": mod_name,
        "runtime_available": mod_name is not None,
        "model_url": GNM_EDGE_XXS_MODEL_URL,
        "metadata_url": GNM_EDGE_XXS_METADATA_URL,
        "docs_url": GNM_DOCS_URL,
    }
    return status


def gnm_guidance_text(status: Optional[Dict[str, object]] = None) -> str:
    st = status or {}
    lines = [
        "GNM GLR Edge XXS 확장 어댑터를 사용할 수 없습니다.",
        f"  · 모델 파일: {'있음' if st.get('model_exists') else '없음'} — {GNM_EDGE_XXS_MODEL_URL}",
        f"  · 메타데이터: {'있음' if st.get('metadata_exists') else '없음'} — {GNM_EDGE_XXS_METADATA_URL}",
        f"  · LiteRT 런타임: {st.get('runtime') or '없음'} — `pip install ai-edge-litert` (또는 tflite-runtime)",
        f"  · 공식 문서: {GNM_DOCS_URL} · 소스: {GNM_GITHUB_URL} (Apache-2.0) · Kaggle: {GNM_KAGGLE_HANDLE}",
        "  · 참고: GLR edge_xxs는 729개 랜드마크만 출력합니다. 68개 OpenXR 블렌드셰이프는",
        "    GNM 전체 파이프라인(GMR ViT-Large + JAX Fitter + OpenXR Mapper)이 필요하며,",
        "    CPU 실시간용으로는 MediaPipe 기본 엔진을 권장합니다.",
    ]
    return "\n".join(lines)


def _download(url: str, dest: Path, progress: Optional[Callable[[int, int], None]] = None) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "vtube-face-tracker-pc/1.0"})
    fd, tmp_name = tempfile.mkstemp(prefix=dest.name + ".", suffix=".part", dir=str(dest.parent))
    os.close(fd)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, open(tmp_name, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if progress is not None:
                    progress(done, total)
        os.replace(tmp_name, dest)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise RuntimeError(f"GNM 모델 다운로드 실패: {url} ({exc})") from exc
    return dest


def download_gnm_edge_xxs(
    dest_dir: str,
    progress: Optional[Callable[[int, int], None]] = None,
) -> Tuple[str, str]:
    """Download the official GLR edge_xxs `model.tflite`(~33MB) + `metadata.json`.

    Existing files are skipped. Returns (model_path, metadata_path).
    """
    d = Path(dest_dir)
    model_path = d / "model.tflite"
    meta_path = d / "metadata.json"
    if not model_path.is_file() or model_path.stat().st_size == 0:
        _download(GNM_EDGE_XXS_MODEL_URL, model_path, progress)
    if not meta_path.is_file() or meta_path.stat().st_size == 0:
        _download(GNM_EDGE_XXS_METADATA_URL, meta_path, progress)
    return str(model_path), str(meta_path)


class GnmEdgeXxsLandmarks:
    """실제 LiteRT 추론 래퍼 (모델이 있을 때만)."""

    def __init__(self, model_path: str, metadata_path: Optional[str] = None, num_threads: int = 2) -> None:
        self.model_path = str(model_path)
        self.metadata_path = str(metadata_path) if metadata_path else None
        self.num_threads = int(num_threads)
        self.metadata: Dict[str, object] = {}
        self._interp = None
        self._np = None
        self._in = None
        self._out_landmarks = None
        self._out_variances = None

    def load(self) -> None:
        status = gnm_status(self.model_path, self.metadata_path)
        if not status["model_exists"]:
            raise EngineUnavailable(gnm_guidance_text(status))
        mod_name, interp_cls = _find_runtime()
        if interp_cls is None:
            raise EngineUnavailable(gnm_guidance_text(status))
        try:
            import numpy as np
        except Exception as exc:  # pragma: no cover - numpy is in requirements
            raise EngineUnavailable(f"numpy가 필요합니다: {exc}")
        self._np = np
        interp = interp_cls(model_path=self.model_path, num_threads=self.num_threads)
        interp.allocate_tensors()
        inputs = interp.get_input_details()
        outputs = interp.get_output_details()
        if len(inputs) < 1 or len(outputs) < 2:
            raise EngineUnavailable(
                f"GNM 모델 텐서 구성이 예상과 다릅니다(inputs={len(inputs)}, outputs={len(outputs)}). "
                "공식 glr_head_small model.tflite인지 확인하세요."
            )
        in_shape = tuple(int(d) for d in inputs[0]["shape"])
        if in_shape != (1, ROI_SIZE, ROI_SIZE, 3):
            raise EngineUnavailable(
                f"GNM GLR 입력 shape {in_shape} 가 (1,{ROI_SIZE},{ROI_SIZE},3)와 다릅니다."
            )
        # outputs: landmarks_pixel [1,729,2], landmarks_variances [1,729,1] (순서는 이름/dim으로 판별)
        lm_idx = var_idx = None
        for i, det in enumerate(outputs):
            shp = tuple(int(d) for d in det["shape"])
            if len(shp) == 3 and shp[1] == _MEAN_LANDMARKS and shp[2] == 2:
                lm_idx = i
            elif len(shp) == 3 and shp[1] == _MEAN_LANDMARKS and shp[2] == 1:
                var_idx = i
        if lm_idx is None or var_idx is None:
            raise EngineUnavailable(
                f"GNM GLR 출력 shape를 해석하지 못했습니다: {[tuple(int(d) for d in o['shape']) for o in outputs]}"
            )
        self._interp = interp
        self._in = inputs[0]
        self._out_landmarks = outputs[lm_idx]
        self._out_variances = outputs[var_idx]
        if self.metadata_path and os.path.isfile(self.metadata_path):
            try:
                self.metadata = json.loads(Path(self.metadata_path).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self.metadata = {}

    @property
    def loaded(self) -> bool:
        return self._interp is not None

    def infer_roi(self, roi_rgb):
        """roi_rgb: 448x448x3 RGB uint8 (numpy). Returns (landmarks[729][2], variances[729])."""
        if self._interp is None:
            raise EngineUnavailable("GnmEdgeXxsLandmarks.load()를 먼저 호출하세요")
        np = self._np
        arr = np.asarray(roi_rgb)
        if arr.shape != (ROI_SIZE, ROI_SIZE, 3):
            raise ValueError(f"ROI shape must be ({ROI_SIZE},{ROI_SIZE},3), got {arr.shape}")
        if arr.dtype != self._in["dtype"]:
            arr = arr.astype(self._in["dtype"])
        self._interp.set_tensor(self._in["index"], np.expand_dims(arr, axis=0))
        self._interp.invoke()
        lm = self._interp.get_tensor(self._out_landmarks["index"])[0]
        var = self._interp.get_tensor(self._out_variances["index"])[0]
        return lm.tolist(), var.reshape(-1).tolist()


class GnmEdgeXxsEngine(BaseEngine):
    """GNM GLR edge_xxs 확장 엔진 (랜드마크 전용 · 선택형).

    * 얼굴 ROI는 OpenCV 번들 Haar cascade로 찾는다(추가 다운로드 없음).
    * 출력은 729개 랜드마크뿐이며 `blendshapes`는 비어 있다. 파이프라인은
      이 엔진을 선택하면 상태 표시줄에 "랜드마크 전용 — 표정 없음"을 안내한다.
    """

    name = "GNM GLR Edge XXS (랜드마크 전용)"

    def __init__(self, model_path: str, metadata_path: Optional[str] = None, roi_expansion: float = 0.2) -> None:
        self.adapter = GnmEdgeXxsLandmarks(model_path, metadata_path)
        self.roi_expansion = float(roi_expansion)
        self._cascade = None
        self._np = None
        self._cv2 = None
        self.last_note = ""

    def load(self) -> None:
        self.adapter.load()
        try:
            import cv2
            import numpy as np
        except Exception as exc:
            raise EngineUnavailable(f"OpenCV/numpy가 필요합니다: {exc}")
        self._cv2 = cv2
        self._np = np
        try:
            cascade_path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
            self._cascade = cv2.CascadeClassifier(cascade_path)
        except Exception:
            self._cascade = None
        roi = (self.adapter.metadata.get("roi_info") or {}) if isinstance(self.adapter.metadata, dict) else {}
        if isinstance(roi, dict) and isinstance(roi.get("expansion_factor"), (int, float)):
            self.roi_expansion = float(roi["expansion_factor"])

    def _find_face_roi(self, frame_bgr) -> Optional[Tuple[int, int, int, int]]:
        if self._cascade is None or self._cv2 is None:
            return None
        try:
            gray = self._cv2.cvtColor(frame_bgr, self._cv2.COLOR_BGR2GRAY)
            faces = self._cascade.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=4, minSize=(60, 60))
        except Exception:
            return None
        if faces is None or len(faces) == 0:
            return None
        x, y, w, h = [int(v) for v in faces[0]]
        return x, y, w, h

    def _crop(self, frame_bgr, roi: Tuple[int, int, int, int]):
        cv2 = self._cv2
        np = self._np
        fh, fw = frame_bgr.shape[:2]
        x, y, w, h = roi
        cx, cy = x + w / 2.0, y + h / 2.0
        side = max(w, h) * (1.0 + 2.0 * self.roi_expansion)
        side = max(16.0, side)
        x0 = int(round(cx - side / 2.0))
        y0 = int(round(cy - side / 2.0))
        x1 = int(round(cx + side / 2.0))
        y1 = int(round(cy + side / 2.0))
        pad_l, pad_t = max(0, -x0), max(0, -y0)
        pad_r, pad_b = max(0, x1 - fw), max(0, y1 - fh)
        x0c, y0c = max(0, x0), max(0, y0)
        x1c, y1c = min(fw, x1), min(fh, y1)
        if x1c <= x0c or y1c <= y0c:
            return None, None
        crop = frame_bgr[y0c:y1c, x0c:x1c]
        if pad_l or pad_t or pad_r or pad_b:
            crop = cv2.copyMakeBorder(crop, pad_t, pad_b, pad_l, pad_r, cv2.BORDER_CONSTANT, value=(0, 0, 0))
        resized = cv2.resize(crop, (ROI_SIZE, ROI_SIZE), interpolation=cv2.INTER_LINEAR)
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        scale = side / float(ROI_SIZE)
        return np.ascontiguousarray(rgb), (x0, y0, scale)

    def process(self, frame, timestamp_ms: int) -> FaceResult:
        if not self.adapter.loaded:
            raise EngineUnavailable("GnmEdgeXxsEngine.load()를 먼저 호출하세요")
        if frame is None:
            return FaceResult(found=False)
        roi = self._find_face_roi(frame)
        if roi is None:
            self.last_note = "얼굴 ROI를 찾지 못했습니다(Haar cascade)"
            return FaceResult(found=False, note=self.last_note)
        try:
            rgb_roi, mapping = self._crop(frame, roi)
            if rgb_roi is None:
                return FaceResult(found=False, note="ROI 크롭 실패")
            landmarks, variances = self.adapter.infer_roi(rgb_roi)
        except Exception as exc:
            return FaceResult(found=False, note=f"GNM 추론 오류: {type(exc).__name__}")
        x0, y0, scale = mapping
        frame_landmarks = [[x0 + px * scale, y0 + py * scale] for px, py in landmarks]
        self.last_note = "GNM GLR 729 랜드마크 전용(블렌드셰이프 없음)"
        return FaceResult(
            found=True,
            blendshapes={},
            landmarks_729=frame_landmarks,
            note=self.last_note,
        )


def create_gnm_engine(settings) -> GnmEdgeXxsEngine:
    """설정 경로의 GNM 엔진을 생성한다(로드 실패 시 EngineUnavailable + 안내)."""
    engine = GnmEdgeXxsEngine(
        model_path=getattr(settings, "gnm_model_path", "models/gnm/v4_0/tflite/glr_head_small/model.tflite"),
        metadata_path=getattr(settings, "gnm_metadata_path", None),
    )
    return engine
