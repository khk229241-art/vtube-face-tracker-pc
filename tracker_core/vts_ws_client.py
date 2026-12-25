"""VTube Studio API (WebSocket ws://127.0.0.1:8001) 연동 모듈.

* 패킷 빌더(`build_*_request`)와 검증 함수는 순수 stdlib(json)로 동작한다.
* 실제 연결은 선택 패키지 `websockets`가 설치되어 있을 때만 시도하며,
  없으면 `VtsSenderService.start()`가 깔끔한 안내 메시지를 남기고 꺼진다.

프로토콜 요약 (VTube Studio Public API 1.0):
  요청 공통: {"apiName": "VTubeStudioPublicAPI", "apiVersion": "1.0",
             "requestID": "...", "messageType": "<Type>", "data": {...}}
  1) AuthenticationTokenRequest {pluginName, pluginDeveloper} -> authenticationToken
     (VTube Studio 화면에 뜬 플러그인 승인 팝업을 사용자가 한 번 허용)
  2) AuthenticationRequest {pluginName, pluginDeveloper, authenticationToken}
  3) InputParameterListRequest -> defaultParameters/customParameters [{name,value,min,max,defaultValue}]
  4) InjectParameterDataRequest {faceFound, mode:"set", parameterValues:[{id, value}]}
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

VTS_API_NAME = "VTubeStudioPublicAPI"
VTS_API_VERSION = "1.0"
VTS_DEFAULT_URL = "ws://127.0.0.1:8001"
INSTALL_HINT = (
    "VTube Studio API 송출에는 선택 패키지 'websockets'가 필요합니다. "
    "PowerShell/CMD에서 `.venv\\Scripts\\pip install websockets`를 실행한 뒤 다시 시도하세요. "
    "(웹소켓 없이도 VMC/VRChat 송출은 정상 동작합니다.)"
)


# ---------------------------------------------------------------------------
# Packet builders (pure stdlib — unit-testable without websockets)
# ---------------------------------------------------------------------------
def build_request(message_type: str, data: Optional[Mapping[str, Any]] = None, request_id: Optional[str] = None) -> Dict[str, Any]:
    packet: Dict[str, Any] = {
        "apiName": VTS_API_NAME,
        "apiVersion": VTS_API_VERSION,
        "messageType": str(message_type),
    }
    if request_id is not None:
        packet["requestID"] = str(request_id)[:64]
    if data is not None:
        packet["data"] = dict(data)
    return packet


def build_authentication_token_request(
    plugin_name: str = "VTube Face Tracker PC",
    plugin_developer: str = "vtube-face-tracker-pc",
    request_id: Optional[str] = "auth-token",
) -> Dict[str, Any]:
    return build_request(
        "AuthenticationTokenRequest",
        {"pluginName": str(plugin_name), "pluginDeveloper": str(plugin_developer)},
        request_id,
    )


def build_authentication_request(
    plugin_name: str,
    plugin_developer: str,
    authentication_token: str,
    request_id: Optional[str] = "auth",
) -> Dict[str, Any]:
    return build_request(
        "AuthenticationRequest",
        {
            "pluginName": str(plugin_name),
            "pluginDeveloper": str(plugin_developer),
            "authenticationToken": str(authentication_token),
        },
        request_id,
    )


def build_input_parameter_list_request(request_id: Optional[str] = "params") -> Dict[str, Any]:
    return build_request("InputParameterListRequest", None, request_id)


def build_inject_parameter_data_request(
    parameter_values: Any,
    face_found: bool = True,
    mode: str = "set",
    request_id: Optional[str] = "inject",
) -> Dict[str, Any]:
    """parameter_values: {id: value} 매핑 또는 [{"id","value"[,"weight"]}] 시퀀스."""
    values: List[Dict[str, Any]] = []
    if isinstance(parameter_values, Mapping):
        for pid, value in parameter_values.items():
            values.append({"id": str(pid), "value": float(value)})
    else:
        for item in parameter_values:
            if not isinstance(item, Mapping) or "id" not in item or "value" not in item:
                continue
            entry: Dict[str, Any] = {"id": str(item["id"]), "value": float(item["value"])}
            if "weight" in item and item["weight"] is not None:
                entry["weight"] = float(item["weight"])
            values.append(entry)
    return build_request(
        "InjectParameterDataRequest",
        {
            "faceFound": bool(face_found),
            "mode": "add" if str(mode).lower() == "add" else "set",
            "parameterValues": values,
        },
        request_id,
    )


def validate_inject_request(packet: Mapping[str, Any]) -> List[str]:
    """InjectParameterDataRequest 스키마 검증. 문제 목록(빈 리스트=통과)을 돌려준다."""
    errors: List[str] = []
    if not isinstance(packet, Mapping):
        return ["packet must be a mapping"]
    if packet.get("apiName") != VTS_API_NAME:
        errors.append("apiName must be 'VTubeStudioPublicAPI'")
    if str(packet.get("apiVersion")) != VTS_API_VERSION:
        errors.append("apiVersion must be '1.0'")
    if packet.get("messageType") != "InjectParameterDataRequest":
        errors.append("messageType must be 'InjectParameterDataRequest'")
    if "requestID" in packet and (not isinstance(packet["requestID"], str) or not 1 <= len(packet["requestID"]) <= 64):
        errors.append("requestID must be a 1..64 char ASCII string")
    data = packet.get("data")
    if not isinstance(data, Mapping):
        errors.append("data must be a mapping")
        return errors
    if not isinstance(data.get("faceFound"), bool):
        errors.append("data.faceFound must be a bool")
    if data.get("mode", "set") not in ("set", "add"):
        errors.append("data.mode must be 'set' or 'add'")
    pv = data.get("parameterValues")
    if not isinstance(pv, list) or len(pv) == 0:
        errors.append("data.parameterValues must be a non-empty list")
        return errors
    for i, entry in enumerate(pv):
        if not isinstance(entry, Mapping):
            errors.append(f"parameterValues[{i}] must be an object")
            continue
        if not isinstance(entry.get("id"), str) or not entry.get("id"):
            errors.append(f"parameterValues[{i}].id must be a non-empty string")
        v = entry.get("value")
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            errors.append(f"parameterValues[{i}].value must be a number")
        elif not (-1000000.0 <= float(v) <= 1000000.0):
            errors.append(f"parameterValues[{i}].value out of range (-1e6..1e6)")
        if "weight" in entry:
            w = entry["weight"]
            if isinstance(w, bool) or not isinstance(w, (int, float)) or not (0.0 <= float(w) <= 1.0):
                errors.append(f"parameterValues[{i}].weight must be in 0..1")
    return errors


# ---------------------------------------------------------------------------
# Normalized tracker output -> VTube Studio parameter values
# ---------------------------------------------------------------------------
def compute_vts_normalized(
    blendshapes: Mapping[str, float],
    head_yaw: float = 0.0,
    head_pitch: float = 0.0,
    head_roll: float = 0.0,
) -> Dict[str, Tuple[float, str]]:
    """Map tracker output to VTS parameters in their *semantic* units.

    Returns {parameter_id: (value, kind)} where kind is:
      "deg"    -> absolute degrees (range from parameter list, e.g. -30..30)
      "unit"   -> 0..1
      "signed" -> -1..1
    """
    def g(name: str) -> float:
        try:
            v = float(blendshapes.get(name, 0.0))
        except (TypeError, ValueError):
            return 0.0
        return 0.0 if v != v else max(0.0, min(1.0, v))

    def clamp_s(v: float) -> float:
        return max(-1.0, min(1.0, v))

    blink_l = g("eyeBlinkLeft")
    blink_r = g("eyeBlinkRight")
    out: Dict[str, Tuple[float, str]] = {
        "FaceAngleX": (float(head_yaw), "deg"),
        "FaceAngleY": (float(head_pitch), "deg"),
        "FaceAngleZ": (float(head_roll), "deg"),
        "EyeOpenLeft": (clamp_s(1.0 - blink_l), "unit"),
        "EyeOpenRight": (clamp_s(1.0 - blink_r), "unit"),
        "EyeLeftX": (clamp_s(g("eyeLookOutLeft") - g("eyeLookInLeft")), "signed"),
        "EyeRightX": (clamp_s(g("eyeLookOutRight") - g("eyeLookInRight")), "signed"),
        "EyeLeftY": (clamp_s(g("eyeLookUpLeft") - g("eyeLookDownLeft")), "signed"),
        "EyeRightY": (clamp_s(g("eyeLookUpRight") - g("eyeLookDownRight")), "signed"),
        "BrowLeftY": (clamp_s(0.5 * g("browInnerUp") + g("browOuterUpLeft") - g("browDownLeft")), "signed"),
        "BrowRightY": (clamp_s(0.5 * g("browInnerUp") + g("browOuterUpRight") - g("browDownRight")), "signed"),
        "MouthOpen": (g("jawOpen"), "unit"),
        "MouthSmile": (clamp_s(0.5 * (g("mouthSmileLeft") + g("mouthSmileRight"))), "unit"),
        "MouthX": (clamp_s(g("mouthRight") - g("mouthLeft")), "signed"),
        "CheekPuff": (g("cheekPuff"), "unit"),
    }
    return out


def map_normalized_to_bounds(
    normalized: Mapping[str, Tuple[float, str]],
    bounds: Optional[Mapping[str, Tuple[float, float]]] = None,
) -> Dict[str, float]:
    """Convert semantic values into absolute parameter values using the
    min/max reported by VTube Studio (`InputParameterListResponse`).

    Parameters missing from `bounds` are skipped (when bounds is provided) so we
    never inject a parameter that does not exist on the current model.
    """
    out: Dict[str, float] = {}
    for pid, (value, kind) in normalized.items():
        if bounds is not None and pid not in bounds:
            continue
        lo, hi = (bounds.get(pid, (-1.0, 1.0)) if bounds is not None else (-1.0, 1.0))
        if kind == "deg":
            v = max(lo, min(hi, value))
        elif kind == "unit":
            v = lo + max(0.0, min(1.0, value)) * (hi - lo)
        else:  # signed -1..1
            v = lo + (max(-1.0, min(1.0, value)) + 1.0) * 0.5 * (hi - lo)
        out[pid] = float(v)
    return out


def parse_parameter_bounds(response: Mapping[str, Any]) -> Dict[str, Tuple[float, float]]:
    """Extract {name: (min, max)} from an InputParameterListResponse."""
    bounds: Dict[str, Tuple[float, float]] = {}
    data = response.get("data") if isinstance(response, Mapping) else None
    if not isinstance(data, Mapping):
        return bounds
    for key in ("defaultParameters", "customParameters"):
        for item in data.get(key, []) or []:
            if not isinstance(item, Mapping):
                continue
            name = item.get("name")
            lo = item.get("min")
            hi = item.get("max")
            if isinstance(name, str) and isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and hi > lo:
                bounds[name] = (float(lo), float(hi))
    return bounds


# ---------------------------------------------------------------------------
# Optional live service (requires `websockets` >= 12 sync client)
# ---------------------------------------------------------------------------
class VtsSenderService:
    """Background thread that authenticates with VTube Studio and injects the
    latest parameter values (latest-wins queue)."""

    def __init__(
        self,
        url: str = VTS_DEFAULT_URL,
        plugin_name: str = "VTube Face Tracker PC",
        plugin_developer: str = "vtube-face-tracker-pc",
        token: str = "",
        on_status: Optional[Callable[[str], None]] = None,
        on_token: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.url = str(url or VTS_DEFAULT_URL)
        self.plugin_name = str(plugin_name)
        self.plugin_developer = str(plugin_developer)
        self.token = str(token or "")
        self.on_status = on_status
        self.on_token = on_token
        self._lock = threading.Lock()
        self._latest: Optional[Dict[str, float]] = None
        self._latest_face = True
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.status = "중지됨"
        self.bounds: Optional[Dict[str, Tuple[float, float]]] = None
        self.sent_frames = 0
        self.errors = 0

    # -- status ---------------------------------------------------------
    def _set_status(self, text: str) -> None:
        self.status = text
        cb = self.on_status
        if cb is not None:
            try:
                cb(text)
            except Exception:
                pass

    @staticmethod
    def available() -> bool:
        try:
            import importlib
            importlib.import_module("websockets.sync.client")
            return True
        except Exception:
            return False

    # -- public API -----------------------------------------------------
    def start(self) -> bool:
        if not self.available():
            self._set_status(INSTALL_HINT)
            return False
        if self._thread is not None and self._thread.is_alive():
            return True
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="vts-ws", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()
        t = self._thread
        if t is not None and t.is_alive():
            t.join(timeout=2.0)
        self._thread = None
        if self.status not in ("중지됨", INSTALL_HINT):
            self._set_status("중지됨")

    def submit(self, parameter_values: Mapping[str, float], face_found: bool = True) -> None:
        with self._lock:
            self._latest = dict(parameter_values)
            self._latest_face = bool(face_found)

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    # -- worker ---------------------------------------------------------
    def _recv_json(self, ws, timeout: float = 2.0) -> Optional[Dict[str, Any]]:
        try:
            raw = ws.recv(timeout=timeout)
        except TimeoutError:
            return None
        if isinstance(raw, (bytes, bytearray)):
            raw = raw.decode("utf-8", errors="replace")
        try:
            msg = json.loads(raw)
        except (TypeError, ValueError):
            return None
        return msg if isinstance(msg, dict) else None

    def _run(self) -> None:
        try:
            from websockets.sync.client import connect
        except Exception:
            self._set_status(INSTALL_HINT)
            return
        try:
            with connect(self.url, open_timeout=2.0, close_timeout=1.0, max_size=4 * 1024 * 1024) as ws:
                token = self.token
                if not token:
                    self._set_status("VTube Studio 승인 대기 중… (VTube Studio 화면의 플러그인 팝업을 허용하세요)")
                    ws.send(json.dumps(build_authentication_token_request(self.plugin_name, self.plugin_developer)))
                    resp = self._recv_json(ws, timeout=60.0)
                    if not resp or resp.get("messageType") != "AuthenticationTokenResponse":
                        self.errors += 1
                        self._set_status("VTube Studio 토큰 요청 실패 — 연결/API 설정을 확인하세요")
                        return
                    token = str((resp.get("data") or {}).get("authenticationToken") or "")
                    if not token:
                        self._set_status("VTube Studio 토큰 없음")
                        return
                    if self.on_token is not None:
                        try:
                            self.on_token(token)
                        except Exception:
                            pass
                ws.send(
                    json.dumps(
                        build_authentication_request(self.plugin_name, self.plugin_developer, token)
                    )
                )
                resp = self._recv_json(ws, timeout=5.0)
                if not resp or not (resp.get("data") or {}).get("authenticated"):
                    self.errors += 1
                    self._set_status("VTube Studio 인증 거부 — 토큰을 지우고 다시 승인하세요")
                    return
                ws.send(json.dumps(build_input_parameter_list_request()))
                resp = self._recv_json(ws, timeout=5.0)
                if resp:
                    self.bounds = parse_parameter_bounds(resp)
                self._set_status("VTube Studio 연결됨")
                req_id = 0
                last_drain = time.monotonic()
                while not self._stop.is_set():
                    with self._lock:
                        values = self._latest
                        face_found = self._latest_face
                        self._latest = None
                    if values:
                        req_id += 1
                        packet = build_inject_parameter_data_request(
                            values, face_found=face_found, request_id=f"inj{req_id % 100000}"
                        )
                        ws.send(json.dumps(packet))
                        self.sent_frames += 1
                    else:
                        time.sleep(0.004)
                    now = time.monotonic()
                    if now - last_drain > 1.0:
                        last_drain = now
                        try:
                            while True:
                                msg = self._recv_json(ws, timeout=0.001)
                                if msg is None:
                                    break
                        except Exception:
                            pass
        except Exception as exc:  # 연결 끊김/서버 없음 등
            self.errors += 1
            self._set_status(f"VTube Studio 연결 끊김/실패: {type(exc).__name__}. VTube Studio API 사용을 켜고 8001 포트를 확인하세요.")
