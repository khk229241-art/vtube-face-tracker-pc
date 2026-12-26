"""아바타 스튜디오 · AI 제작 보조 (순수 stdlib, 선택형 PIL 불필요).

구성
----
1. 무료 버츄얼 제작 앱 카탈로그 + 사용자 지정 `.exe` 슬롯
2. 캐릭터 한 줄 설명 → 일관성 유지 12종 표정 프롬프트 세트
   (기본 4종: idle_open / blink_closed / talk_open / blink_talk
    + 세부 감정 8종: happy / sad / angry / surprised / shy / sleepy / wink_left / wink_right)
3. AI 이미지 생성 연동 (기본 OFF · 프롬프트만 모드가 기본, 사용자가 버튼을 누를 때만 호출)
   - `prompt_only` (무료·오프라인) / `local_sd` (Stable Diffusion WebUI API) /
     `openai_compatible` (OpenAI 호환 이미지 API, 본인 키)
4. VRM(.vrm = GLB+JSON) 리깅·표정 자동 점검기 `inspect_vrm_file`
5. PNGTuber 4/12장 세트 패키저 `package_pngtuber_pack`

솔직한 한계
-----------
2D 일러스트 1장을 프로급 Live2D `.moc3`로 완전 자동 리깅하는 것은 무료·오픈소스
AI만으로 안정적이지 않다. 그래서 이 앱은 **(A) VRoid Studio(.vrm, 3D 자동 리깅)**
또는 **(B) PNGTuber 4장/12장(2D, 리깅 0초)** 경로를 권장한다.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import struct
import urllib.error
import urllib.request
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple, Union

from .openxr_arkit_mapper import ARKIT_52
from .performance import LOW_12

# ---------------------------------------------------------------------------
# 1. 무료 아바타 제작 앱 카탈로그
# ---------------------------------------------------------------------------
FREE_AVATAR_APPS: List[Dict[str, Any]] = [
    {
        "id": "vroid_studio",
        "name": "VRoid Studio",
        "kind": "3D (.vrm)",
        "recommended": True,
        "badge": "3D 가장 추천",
        "rigging": "자동 리깅 + 표정 내장 (.vrm 그대로 VSeeFace/Warudo에서 사용)",
        "url": "https://vroid.com/en/studio",
        "license_note": "무료 (공식 배포) — 최신 라이선스 조건은 공식 페이지에서 확인",
        "notes": "3D 아바타를 무료로 제작·내보내기. 내보낸 .vrm을 이 앱의 'VRM 리깅 점검'으로 확인하세요.",
    },
    {
        "id": "veadotube_mini",
        "name": "veadotube mini",
        "kind": "2D PNGTuber",
        "recommended": True,
        "badge": "2D 초경량 추천",
        "rigging": "리깅 0초 — 이 앱이 만든 PNG 세트(4종/12종)를 그대로 업로드",
        "url": "https://veado.tube/",
        "license_note": "무료 — 최신 라이선스 조건은 공식 페이지에서 확인",
        "notes": "2D 이미지를 3~4장 준비하면 끝. 이 앱의 'PNGTuber 팩 만들기'로 정리된 폴더를 사용하세요.",
    },
    {
        "id": "vseeface",
        "name": "VSeeFace",
        "kind": "VMC 수신 실행기",
        "recommended": False,
        "badge": "VMC 39539 수신",
        "rigging": "아바타 리깅은 안 함 — .vrm을 VMC Protocol(39539)로 구동",
        "url": "https://www.vseeface.icu/",
        "license_note": "무료 — 최신 라이선스 조건은 공식 페이지에서 확인",
        "notes": "VRoid Studio로 만든 .vrm을 VSeeFace에서 열고 VMC 수신을 켜면 이 트래커의 송출이 적용됩니다.",
    },
    {
        "id": "live2d_cubism",
        "name": "Live2D Cubism Free",
        "kind": "2D Live2D (.moc3)",
        "recommended": False,
        "badge": "수동 리깅",
        "rigging": "수동 리깅(파라미터·메쉬 직접 작업) — AI 자동 리깅 아님",
        "url": "https://www.live2d.com/en/cubism/download/",
        "license_note": "무료판은 제한 조건(매출 한도 등)이 있을 수 있어 공식 페이지 확인 필요",
        "notes": "고퀄 2D를 원하면 수동으로 리깅해야 합니다. VTube Studio(WS 8001)와 조합하세요.",
    },
    {
        "id": "custom",
        "name": "사용자 지정 제작 앱",
        "kind": "직접 선택 (.exe 등)",
        "recommended": False,
        "badge": "직접 선택",
        "rigging": "사용자가 고른 프로그램을 그대로 저장·안내",
        "url": "",
        "license_note": "사용자 환경에 따라 다름",
        "notes": ".exe 경로를 직접 지정해 저장할 수 있습니다(이 앱이 자동으로 실행하지는 않습니다).",
    },
]

CUSTOM_APP_ID = "custom"


def list_avatar_apps() -> List[Dict[str, Any]]:
    return [dict(a) for a in FREE_AVATAR_APPS]


def get_avatar_app(app_id: str) -> Optional[Dict[str, Any]]:
    for a in FREE_AVATAR_APPS:
        if a["id"] == app_id:
            return dict(a)
    return None


def app_choices() -> List[Tuple[str, str]]:
    """(id, label) 목록 — GUI 콤보박스용."""
    out = []
    for a in FREE_AVATAR_APPS:
        tag = f" — {a['badge']}" if a.get("badge") else ""
        out.append((a["id"], f"{a['name']}{tag}"))
    return out


def validate_custom_app_path(path: str) -> Tuple[bool, str]:
    """사용자 지정 제작 앱 경로 검증 (존재/파일 여부만; 실행하지 않음)."""
    p = str(path or "").strip().strip('"')
    if not p:
        return False, "경로가 비어 있습니다. 제작 앱(.exe) 경로를 입력하세요."
    pp = Path(p)
    if not pp.exists():
        return False, f"파일을 찾을 수 없습니다: {p}"
    if pp.is_dir():
        return False, f"폴더가 아니라 실행 파일 경로가 필요합니다: {p}"
    if os.name == "nt" and pp.suffix.lower() not in (".exe", ".bat", ".cmd", ".lnk"):
        return False, f"Windows 실행 파일(.exe)이 아닌 것 같습니다: {pp.name}"
    return True, f"저장됨: {pp.name}"


# ---------------------------------------------------------------------------
# 2. 표정 프롬프트 세트 (일관성 유지 12종)
# ---------------------------------------------------------------------------
STYLE_SUFFIX = (
    "high quality anime illustration, cel shaded, glossy eyes, clean lineart, live2d-ready bust portrait, "
    "front-facing, same character, identical hairstyle and outfit, centered, flat plain solid #00FF00 "
    "green-screen background, crisp details, vibrant colors, no text"
)
NEGATIVE_PROMPT = (
    "multiple characters, different outfit, different hairstyle, cropped head, cut-off hair, blurry, "
    "lowres, text, watermark, signature, busy background, extra limbs, realistic photo, 3d render, "
    "green color spill, muddy eyes"
)

EXPRESSION_PROMPTS: List[Dict[str, str]] = [
    {"id": "idle_open", "emotion": "neutral", "role": "idle", "modifier": "neutral relaxed expression, eyes open, mouth closed with a tiny gentle smile, looking at viewer"},
    {"id": "blink_closed", "emotion": "neutral", "role": "blink", "modifier": "eyes fully closed (blink), mouth closed, relaxed neutral face"},
    {"id": "talk_open", "emotion": "neutral", "role": "talk", "modifier": "mouth open mid-speech, eyes open, cheerful talking expression"},
    {"id": "blink_talk", "emotion": "neutral", "role": "blink_talk", "modifier": "eyes fully closed (blink) while mouth is open mid-speech"},
    {"id": "happy", "emotion": "happy", "role": "emotion", "modifier": "big happy smile, raised cheeks, joyful sparkling eyes"},
    {"id": "sad", "emotion": "sad", "role": "emotion", "modifier": "sad expression, downturned mouth, droopy worried eyebrows, teary eyes"},
    {"id": "angry", "emotion": "angry", "role": "emotion", "modifier": "angry expression, furrowed brows, frowning mouth, puffed cheeks"},
    {"id": "surprised", "emotion": "surprised", "role": "emotion", "modifier": "surprised expression, wide eyes, raised eyebrows, open mouth in an O shape"},
    {"id": "shy", "emotion": "shy", "role": "emotion", "modifier": "shy blushing expression, small pursed smile, rosy cheeks, slightly averted gaze"},
    {"id": "sleepy", "emotion": "sleepy", "role": "emotion", "modifier": "sleepy drowsy expression, half-closed eyes, relaxed small mouth, about to yawn"},
    {"id": "wink_left", "emotion": "wink_left", "role": "emotion", "modifier": "playful wink with the eye on the viewer's left closed, other eye open, smiling"},
    {"id": "wink_right", "emotion": "wink_right", "role": "emotion", "modifier": "playful wink with the eye on the viewer's right closed, other eye open, smiling"},
]

BASIC_4_IDS: Tuple[str, ...] = ("idle_open", "blink_closed", "talk_open", "blink_talk")
EMOTION_8_IDS: Tuple[str, ...] = ("happy", "sad", "angry", "surprised", "shy", "sleepy", "wink_left", "wink_right")
ALL_12_IDS: Tuple[str, ...] = BASIC_4_IDS + EMOTION_8_IDS
EXPRESSION_BY_ID: Dict[str, Dict[str, str]] = {e["id"]: e for e in EXPRESSION_PROMPTS}


def generate_prompt_set(
    character_description: str,
    scope: str = "basic4",
    width: int = 1024,
    height: int = 1024,
    style_suffix: str = STYLE_SUFFIX,
    negative_prompt: str = NEGATIVE_PROMPT,
) -> List[Dict[str, Any]]:
    """캐릭터 한 줄 설명 → 일관성 프롬프트 세트 (basic4=4종 / all12=12종)."""
    desc = str(character_description or "").strip() or "cute original anime VTuber character"
    ids = BASIC_4_IDS if scope == "basic4" else ALL_12_IDS
    out: List[Dict[str, Any]] = []
    for eid in ids:
        item = EXPRESSION_BY_ID[eid]
        prompt = f"{desc}. {item['modifier']}. {style_suffix}"
        out.append(
            {
                "id": eid,
                "file": f"{eid}.png",
                "emotion": item["emotion"],
                "role": item["role"],
                "prompt": prompt,
                "negative_prompt": negative_prompt,
                "width": int(width),
                "height": int(height),
            }
        )
    return out


# ---------------------------------------------------------------------------
# 3. 설정 + AI 이미지 생성 연동 (기본 OFF, 사용자가 누를 때만 호출)
# ---------------------------------------------------------------------------
AI_MODES: Tuple[Tuple[str, str], ...] = (
    ("prompt_only", "프롬프트만 생성 (무료·오프라인, 기본)"),
    ("local_sd", "로컬 Stable Diffusion WebUI API (예: http://127.0.0.1:7860)"),
    ("openai_compatible", "OpenAI 호환 이미지 API (본인 API 키)"),
)
SCOPES: Tuple[Tuple[str, str], ...] = (
    ("basic4", "기본 4종만 (빠름·저비용)"),
    ("all12", "전체 12종 (기본 4 + 세부 감정 8)"),
)


@dataclass
class AvatarStudioConfig:
    chosen_app: str = "vroid_studio"
    custom_app_path: str = ""
    ai_mode: str = "prompt_only"
    local_sd_url: str = "http://127.0.0.1:7860"
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    openai_model: str = "gpt-image-1"
    character_description: str = ""
    image_scope: str = "basic4"  # basic4 | all12

    def normalize(self) -> None:
        if get_avatar_app(self.chosen_app) is None:
            self.chosen_app = "vroid_studio"
        if self.ai_mode not in ("prompt_only", "local_sd", "openai_compatible"):
            self.ai_mode = "prompt_only"
        if self.image_scope not in ("basic4", "all12"):
            self.image_scope = "basic4"
        self.custom_app_path = str(self.custom_app_path or "").strip()
        self.local_sd_url = str(self.local_sd_url or "http://127.0.0.1:7860").strip()
        self.openai_base_url = str(self.openai_base_url or "https://api.openai.com/v1").strip()
        self.openai_model = str(self.openai_model or "gpt-image-1").strip()
        self.character_description = str(self.character_description or "").strip()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "chosen_app": self.chosen_app,
            "custom_app_path": self.custom_app_path,
            "ai_mode": self.ai_mode,
            "local_sd_url": self.local_sd_url,
            "openai_base_url": self.openai_base_url,
            "openai_api_key": self.openai_api_key,
            "openai_model": self.openai_model,
            "character_description": self.character_description,
            "image_scope": self.image_scope,
        }

    @classmethod
    def from_dict(cls, data: Optional[Mapping[str, Any]]) -> "AvatarStudioConfig":
        cfg = cls()
        if isinstance(data, Mapping):
            for k in cfg.to_dict().keys():
                if k in data and data[k] is not None:
                    setattr(cfg, k, data[k])
        cfg.normalize()
        return cfg


class ImageGenError(RuntimeError):
    pass


def default_http_post(url: str, headers: Mapping[str, str], body: Mapping[str, Any], timeout: float = 120.0) -> Dict[str, Any]:
    """JSON POST helper (urllib, stdlib only)."""
    payload = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", **dict(headers)}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read()[:300].decode("utf-8", errors="replace")
        except Exception:
            pass
        raise ImageGenError(f"HTTP {exc.code}: {detail or exc.reason}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ImageGenError(f"연결 실패: {exc}") from exc
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise ImageGenError(f"응답 JSON 파싱 실패: {exc}") from exc
    if not isinstance(data, dict):
        raise ImageGenError("응답이 JSON 객체가 아닙니다")
    return data


def default_http_get(url: str, timeout: float = 60.0) -> bytes:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "vtube-face-tracker-pc/1.0"}), timeout=timeout) as resp:
            return resp.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ImageGenError(f"이미지 URL 다운로드 실패: {exc}") from exc


def parse_image_response(
    payload: Mapping[str, Any],
    backend: str,
    http_get: Optional[Callable[[str], bytes]] = None,
) -> List[bytes]:
    """백엔드 응답에서 이미지 바이트 목록 추출 (mock 단위 테스트 대상)."""
    out: List[bytes] = []
    if not isinstance(payload, Mapping):
        raise ImageGenError("응답 형식이 올바르지 않습니다")
    if backend == "local_sd":
        images = payload.get("images")
        if not isinstance(images, list) or not images:
            raise ImageGenError("Stable Diffusion WebUI 응답에 images 배열이 없습니다")
        for item in images:
            if not isinstance(item, str) or not item:
                continue
            b64 = item.split(",", 1)[1] if item.startswith("data:") else item
            try:
                out.append(base64.b64decode(b64))
            except Exception as exc:
                raise ImageGenError(f"이미지 base64 디코딩 실패: {exc}") from exc
    elif backend == "openai_compatible":
        data = payload.get("data")
        if not isinstance(data, list) or not data:
            raise ImageGenError("이미지 API 응답에 data 배열이 없습니다")
        for item in data:
            if not isinstance(item, Mapping):
                continue
            b64 = item.get("b64_json")
            if isinstance(b64, str) and b64:
                try:
                    out.append(base64.b64decode(b64))
                except Exception as exc:
                    raise ImageGenError(f"b64_json 디코딩 실패: {exc}") from exc
            elif isinstance(item.get("url"), str) and item["url"]:
                if http_get is None:
                    raise ImageGenError("URL 이미지 응답은 http_get이 필요합니다")
                out.append(http_get(str(item["url"])))
    else:
        raise ValueError(f"unknown backend: {backend!r}")
    if not out:
        raise ImageGenError("응답에 이미지 데이터가 없습니다")
    return out


def _is_png(data: bytes) -> bool:
    return isinstance(data, (bytes, bytearray)) and bytes(data[:8]) == b"\x89PNG\r\n\x1a\n"


def write_prompts_only(prompt_set: List[Dict[str, Any]], out_dir: Union[str, Path], description: str = "") -> List[str]:
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)
    files: List[str] = []
    payload = {"description": description, "count": len(prompt_set), "prompts": prompt_set}
    jp = d / "prompts.json"
    jp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    files.append(str(jp))
    lines: List[str] = []
    for item in prompt_set:
        lines.append(f"[{item['id']}] ({item['emotion']}) -> {item['file']}")
        lines.append(item["prompt"])
        lines.append(f"negative: {item['negative_prompt']}")
        lines.append("")
    tp = d / "prompts.txt"
    tp.write_text("\n".join(lines), encoding="utf-8")
    files.append(str(tp))
    return files


def generate_images(
    prompt_set: List[Dict[str, Any]],
    config: AvatarStudioConfig,
    out_dir: Union[str, Path],
    http_post: Callable[..., Dict[str, Any]] = default_http_post,
    http_get: Optional[Callable[[str], bytes]] = default_http_get,
    progress: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """프롬프트 세트 → (모드에 따라) 이미지 생성·저장. 실패 시 프롬프트 파일로 폴백."""
    cfg = AvatarStudioConfig.from_dict(config.to_dict())
    cfg.normalize()
    d = Path(out_dir)
    d.mkdir(parents=True, exist_ok=True)
    report: Dict[str, Any] = {
        "mode": cfg.ai_mode,
        "ok": [],
        "failed": [],
        "files": [],
        "prompt_files": [],
        "fallback": None,
        "error": None,
    }
    report["prompt_files"] = write_prompts_only(prompt_set, d, cfg.character_description)

    if cfg.ai_mode == "prompt_only":
        report["fallback"] = "prompt_only"
        return report

    if cfg.ai_mode == "local_sd":
        url = cfg.local_sd_url.rstrip("/") + "/sdapi/v1/txt2img"
        headers: Dict[str, str] = {}
    else:
        base = cfg.openai_base_url.rstrip("/")
        url = base if base.endswith("/images/generations") else base + "/images/generations"
        headers = {"Authorization": f"Bearer {cfg.openai_api_key}"} if cfg.openai_api_key else {}

    for item in prompt_set:
        eid = str(item.get("id", "image"))
        if progress is not None:
            try:
                progress(f"{eid} 생성 중…")
            except Exception:
                pass
        try:
            if cfg.ai_mode == "local_sd":
                body: Dict[str, Any] = {
                    "prompt": item["prompt"],
                    "negative_prompt": item.get("negative_prompt", ""),
                    "width": int(item.get("width", 1024)),
                    "height": int(item.get("height", 1024)),
                    "steps": 24,
                }
            else:
                body = {
                    "model": cfg.openai_model,
                    "prompt": item["prompt"],
                    "size": f"{int(item.get('width', 1024))}x{int(item.get('height', 1024))}",
                    "n": 1,
                    "response_format": "b64_json",
                }
            payload = http_post(url, headers, body, 180.0)
            images = parse_image_response(payload, cfg.ai_mode, http_get=http_get)
            data = images[0]
            if not _is_png(data):
                raise ImageGenError("응답 이미지가 PNG 형식이 아닙니다")
            dest = d / f"{eid}.png"
            tmp = dest.with_suffix(".png.tmp")
            tmp.write_bytes(data)
            os.replace(tmp, dest)
            report["ok"].append(eid)
            report["files"].append(str(dest))
        except Exception as exc:  # 실패해도 다음 항목 계속 + 프롬프트 폴백 유지
            msg = str(exc) or type(exc).__name__
            report["failed"].append({"id": eid, "error": msg})
            if report["error"] is None:
                report["error"] = msg
    if not report["ok"]:
        report["fallback"] = "prompt_only"
    return report


# ---------------------------------------------------------------------------
# 4. VRM 리깅/표정 자동 점검
# ---------------------------------------------------------------------------
GLB_MAGIC = b"glTF"
CHUNK_JSON = 0x4E4F534A  # 'JSON'

EXTENDED_EMOTION_ALIASES: Dict[str, Tuple[str, ...]] = {
    "joy/happy": ("joy", "happy"),
    "sorrow/sad": ("sorrow", "sad"),
    "angry": ("angry",),
    "fun/relaxed": ("fun", "relaxed"),
    "surprised": ("surprised", "surprise"),
}


def _read_glb_json(path: Union[str, Path]) -> Dict[str, Any]:
    p = Path(path)
    data = p.read_bytes()
    if len(data) < 20:
        raise ValueError("파일이 너무 작습니다 (GLB 헤더 없음)")
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    if magic != GLB_MAGIC:
        raise ValueError("glTF/GLB 매직 헤더가 아닙니다 (VRM/GLB 파일이 아님)")
    if version != 2:
        raise ValueError(f"지원하지 않는 glTF 버전입니다: {version}")
    if length > len(data):
        raise ValueError(f"파일이 잘렸습니다 (선언 길이 {length} > 실제 {len(data)})")
    off = 12
    while off + 8 <= len(data):
        clen, ctype = struct.unpack_from("<II", data, off)
        off += 8
        if off + clen > len(data):
            raise ValueError("청크 길이가 파일 범위를 벗어났습니다 (손상된 파일)")
        chunk = data[off : off + clen]
        off += clen
        if ctype == CHUNK_JSON:
            try:
                doc = json.loads(chunk.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as exc:
                raise ValueError(f"JSON 청크 파싱 실패: {exc}") from exc
            if not isinstance(doc, dict):
                raise ValueError("JSON 청크가 객체가 아닙니다")
            return doc
    raise ValueError("JSON 청크가 없습니다")


def _collect_morph_target_names(doc: Mapping[str, Any]) -> List[str]:
    names: List[str] = []
    seen = set()
    for mesh in doc.get("meshes", []) or []:
        if not isinstance(mesh, Mapping):
            continue
        extras = mesh.get("extras")
        if isinstance(extras, Mapping):
            for n in extras.get("targetNames", []) or []:
                if isinstance(n, str) and n not in seen:
                    seen.add(n)
                    names.append(n)
        for prim in mesh.get("primitives", []) or []:
            if not isinstance(prim, Mapping):
                continue
            pext = prim.get("extras")
            if isinstance(pext, Mapping):
                for n in pext.get("targetNames", []) or []:
                    if isinstance(n, str) and n not in seen:
                        seen.add(n)
                        names.append(n)
    return names


def inspect_vrm_file(path: Union[str, Path]) -> Dict[str, Any]:
    """`.vrm`(GLB+JSON)을 파싱해 VRM 버전·표정·ARKit52/핵심12 누락을 진단한다.

    손상/비VRM 파일은 예외 없이 `{"ok": False, "error": ...}` 로 안전 거부한다.
    """
    report: Dict[str, Any] = {
        "ok": False,
        "path": str(path),
        "is_vrm": False,
        "format": None,
        "version": None,
        "expressions": [],
        "preset_expressions": [],
        "custom_expressions": [],
        "morph_target_names": [],
        "arkit52_present": [],
        "arkit52_missing": list(ARKIT_52),
        "arkit52_coverage": 0.0,
        "core12_present": [],
        "core12_missing": list(LOW_12),
        "extended_emotions": {},
        "extended_emotions_missing": [],
        "warnings": [],
        "error": None,
    }
    try:
        doc = _read_glb_json(path)
    except (OSError, ValueError, struct.error) as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        return report

    exts = doc.get("extensions") if isinstance(doc.get("extensions"), Mapping) else {}
    vrm0 = exts.get("VRM") if isinstance(exts, Mapping) else None
    vrm1 = exts.get("VRMC_vrm") if isinstance(exts, Mapping) else None

    presets: List[str] = []
    customs: List[str] = []
    all_expr_names: List[str] = []

    if isinstance(vrm0, Mapping):
        report["is_vrm"] = True
        report["format"] = "VRM 0.x"
        version = vrm0.get("exporterVersion")
        if not version and isinstance(vrm0.get("meta"), Mapping):
            version = vrm0["meta"].get("exporterVersion")
        report["version"] = str(version) if version else "0.x"
        groups = ((vrm0.get("blendShapeMaster") or {}).get("blendShapeGroups") or []) if isinstance(vrm0.get("blendShapeMaster"), Mapping) else []
        for g in groups:
            if not isinstance(g, Mapping):
                continue
            preset = str(g.get("presetName") or "").lower()
            name = str(g.get("name") or preset or "")
            all_expr_names.append(name)
            if preset and preset not in ("unknown", "neutral"):
                presets.append(preset)
            elif preset != "neutral":
                customs.append(name)
    elif isinstance(vrm1, Mapping):
        report["is_vrm"] = True
        report["format"] = "VRM 1.0"
        report["version"] = str(vrm1.get("specVersion") or "1.0")
        exprs = vrm1.get("expressions") if isinstance(vrm1.get("expressions"), Mapping) else {}
        preset_map = exprs.get("preset") if isinstance(exprs.get("preset"), Mapping) else {}
        custom_map = exprs.get("custom") if isinstance(exprs.get("custom"), Mapping) else {}
        for k, v in preset_map.items():
            if isinstance(v, Mapping) and v:
                presets.append(str(k).lower())
                all_expr_names.append(str(k))
        for k, v in custom_map.items():
            if isinstance(v, Mapping) and v:
                customs.append(str(k))
                presets.append(str(k).lower())
                all_expr_names.append(str(k))
    else:
        report["format"] = "glTF (VRM 확장 없음)"
        report["warnings"].append("VRM 확장(VRM / VRMC_vrm)이 없는 일반 glTF/GLB입니다 — VRM 아바타가 아닐 수 있습니다.")
        report["error"] = "VRM 확장이 없습니다"
        return report

    morph_names = _collect_morph_target_names(doc)
    report["morph_target_names"] = morph_names
    report["preset_expressions"] = presets
    report["custom_expressions"] = customs
    report["expressions"] = all_expr_names

    lower_pool = {n.lower() for n in morph_names}
    lower_pool |= {n.lower() for n in all_expr_names}
    lower_pool |= set(presets)

    report["arkit52_present"] = [n for n in ARKIT_52 if n.lower() in lower_pool]
    report["arkit52_missing"] = [n for n in ARKIT_52 if n.lower() not in lower_pool]
    report["arkit52_coverage"] = round(len(report["arkit52_present"]) / float(len(ARKIT_52)) * 100.0, 1)
    report["core12_present"] = [n for n in LOW_12 if n.lower() in lower_pool]
    report["core12_missing"] = [n for n in LOW_12 if n.lower() not in lower_pool]

    ext: Dict[str, Dict[str, Any]] = {}
    missing_ext: List[str] = []
    for label, aliases in EXTENDED_EMOTION_ALIASES.items():
        matched = None
        for alias in aliases:
            if alias in lower_pool:
                matched = alias
                break
        ext[label] = {"found": matched is not None, "matched": matched}
        if matched is None:
            missing_ext.append(label)
    report["extended_emotions"] = ext
    report["extended_emotions_missing"] = missing_ext

    if report["arkit52_missing"]:
        report["warnings"].append(
            f"ARKit 52 중 {len(report['arkit52_missing'])}개가 모프타깃에 없습니다 — PerfectSync 표정은 일부만 동작합니다."
        )
    if missing_ext:
        report["warnings"].append("세부 감정 프리셋 누락: " + ", ".join(missing_ext))
    report["ok"] = True
    return report


def vrm_report_summary(report: Mapping[str, Any]) -> str:
    """GUI/콘솔용 짧은 한국어 요약."""
    if not report.get("ok"):
        return f"진단 실패: {report.get('error')}"
    lines = [
        f"{report.get('format')} {report.get('version')} · 표정 {len(report.get('expressions', []))}개",
        f"ARKit 52: {len(report.get('arkit52_present', []))}/52 ({report.get('arkit52_coverage')}%) · "
        f"핵심 12: {len(report.get('core12_present', []))}/12",
    ]
    miss = report.get("arkit52_missing") or []
    if miss:
        lines.append("누락 ARKit: " + ", ".join(miss[:10]) + (" …" if len(miss) > 10 else ""))
    ext = report.get("extended_emotions") or {}
    have = [k for k, v in ext.items() if v.get("found")]
    lack = [k for k, v in ext.items() if not v.get("found")]
    lines.append(f"세부 감정 프리셋: 있음 {', '.join(have) or '없음'} / 누락 {', '.join(lack) or '없음'}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 5. PNGTuber 팩 패키저
# ---------------------------------------------------------------------------
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def make_solid_png(width: int = 64, height: int = 64, rgb: Tuple[int, int, int] = (120, 180, 255)) -> bytes:
    """순수 stdlib으로 단색 PNG 생성 (placeholder·테스트용)."""
    w = max(1, int(width))
    h = max(1, int(height))
    r, g, b = [max(0, min(255, int(c))) for c in rgb]

    def _chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    row = b"\x00" + bytes([r, g, b]) * w
    raw = row * h
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return PNG_SIGNATURE + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b"")


def build_pngtuber_manifest(name: str = "My PNGTuber", description: str = "", present_ids: Optional[List[str]] = None) -> Dict[str, Any]:
    present = set(present_ids or [])
    sprites: List[Dict[str, Any]] = []
    for eid in ALL_12_IDS:
        if present and eid not in present:
            continue
        item = EXPRESSION_BY_ID[eid]
        sprites.append(
            {
                "key": eid,
                "file": f"{eid}.png",
                "emotion": item["emotion"],
                "role": item["role"],
            }
        )
    emotion_sprites: Dict[str, Dict[str, str]] = {
        "neutral": {
            "open": "idle_open",
            "blink": "blink_closed",
            "talk": "talk_open",
            "blink_talk": "blink_talk",
        }
    }
    for eid in EMOTION_8_IDS:
        if present and eid not in present:
            continue
        emotion = EXPRESSION_BY_ID[eid]["emotion"]
        emotion_sprites[emotion] = {"open": eid, "blink": eid}
    return {
        "version": 1,
        "name": str(name or "My PNGTuber"),
        "description": str(description or ""),
        "generated_by": "vtube-face-tracker-pc avatar_studio",
        "sprite_count": len(sprites),
        "sprites": sprites,
        "emotion_sprites": emotion_sprites,
        "emotion_order": ["neutral", "happy", "sad", "angry", "surprised", "shy", "sleepy", "wink_left", "wink_right"],
        "veadotube_mini_hint": {
            "idle": "idle_open.png",
            "talking": "talk_open.png",
            "blink": "blink_closed.png (또는 blink_talk.png)",
            "extra_emotions": "happy / sad / angry / surprised / shy / sleepy / wink_left / wink_right (선택)",
        },
    }


def package_pngtuber_pack(
    images: Mapping[str, Union[bytes, bytearray, str, Path]],
    out_dir: Union[str, Path],
    name: str = "My PNGTuber",
    description: str = "",
) -> Dict[str, Any]:
    """4장(필수) + 세부 감정 8장(선택) 이미지를 PNGTuber 팩 폴더로 정리한다.

    * 기본 4종(`idle_open`, `blink_closed`, `talk_open`, `blink_talk`)이 없으면 ValueError.
    * PNG 시그니처가 아닌 데이터는 거부한다.
    * `manifest.json` + `<id>.png` 파일로 출력.
    """
    basic_missing = [eid for eid in BASIC_4_IDS if eid not in images]
    if basic_missing:
        raise ValueError("PNGTuber 기본 4종 이미지가 필요합니다. 누락: " + ", ".join(basic_missing))
    unknown = [k for k in images if k not in ALL_12_IDS]
    if unknown:
        raise ValueError("알 수 없는 이미지 키: " + ", ".join(map(str, unknown)))

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written: List[str] = []
    present: List[str] = []
    for eid in ALL_12_IDS:
        if eid not in images:
            continue
        src = images[eid]
        if isinstance(src, (bytes, bytearray)):
            data = bytes(src)
        else:
            data = Path(src).read_bytes()
        if not _is_png(data):
            raise ValueError(f"'{eid}' 이미지가 PNG가 아닙니다")
        dest = out / f"{eid}.png"
        dest.write_bytes(data)
        written.append(dest.name)
        present.append(eid)
    manifest = build_pngtuber_manifest(name=name, description=description, present_ids=present)
    mp = out / "manifest.json"
    mp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    warnings: List[str] = []
    missing_ext = [e for e in EMOTION_8_IDS if e not in present]
    if missing_ext:
        warnings.append("세부 감정 8종 중 아직 없는 스프라이트: " + ", ".join(missing_ext))
    return {
        "ok": True,
        "out_dir": str(out),
        "files": written + ["manifest.json"],
        "manifest": manifest,
        "sprite_count": len(present),
        "warnings": warnings,
    }


def copy_file(src: Union[str, Path], dest_dir: Union[str, Path]) -> str:
    d = Path(dest_dir)
    d.mkdir(parents=True, exist_ok=True)
    dest = d / Path(src).name
    shutil.copyfile(src, dest)
    return str(dest)
