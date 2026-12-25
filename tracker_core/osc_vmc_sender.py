"""순수 Python stdlib OSC 인코더/디코더 + VMC Protocol · VRChat OSC · JSON UDP 송출기.

* 외부 `python-osc` 없이 동작한다 (struct만 사용).
* VMC Protocol (VSeeFace / Warudo / VNyan 등, 기본 UDP 39539):
    - `/VMC/Ext/OK`            ,i 1
    - `/VMC/Ext/T`             ,f time
    - `/VMC/Ext/Blend/Val`     ,s name ,f value   (변경된 것만 — 델타 게이트)
    - `/VMC/Ext/Blend/Apply`
    - `/VMC/Ext/Root/Pos`      ,s "Root" ,fff pos ,ffff quat
    - `/VMC/Ext/Bone/Pos`      ,s "Head" ,fff pos ,ffff quat
* VRChat OSC (기본 127.0.0.1:9000):
    - `/avatar/parameters/HeadYaw` (float, -1..1) 등 / `/avatar/parameters/EyeBlinkLeft` (0..1)
* 델타 게이트(`DeltaGate`): 직전 전송값과 `delta_threshold` 미만 차이는 스킵하고,
  `heartbeat_s`마다 강제 재전송(동기화)하여 수신 측 누락을 막는다.
  절감률(%) = skipped / total * 100.
"""

from __future__ import annotations

import json
import math
import socket
import struct
import time
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# OSC primitives
# ---------------------------------------------------------------------------
_OSC_TYPES = ("i", "f", "s", "b", "d", "h", "T", "F")


def _pad4(data: bytes) -> bytes:
    rem = len(data) % 4
    return data if rem == 0 else data + b"\x00" * (4 - rem)


def _osc_string(text: str) -> bytes:
    raw = text.encode("utf-8") + b"\x00"
    return _pad4(raw)


def encode_osc_message(address: str, *args) -> bytes:
    """Encode an OSC 1.0 message. Supported arg types: str, float, int, bytes, bool."""
    if not address.startswith("/"):
        raise ValueError(f"OSC address must start with '/': {address!r}")
    tags = ","
    payload = bytearray()
    for a in args:
        if isinstance(a, bool):
            tags += "T" if a else "F"
        elif isinstance(a, int):
            tags += "i"
            payload += struct.pack(">i", a)
        elif isinstance(a, float):
            if not math.isfinite(a):
                a = 0.0
            tags += "f"
            payload += struct.pack(">f", a)
        elif isinstance(a, str):
            tags += "s"
            payload += _osc_string(a)
        elif isinstance(a, (bytes, bytearray)):
            blob = bytes(a)
            tags += "b"
            payload += struct.pack(">i", len(blob)) + _pad4(blob)
        else:
            raise TypeError(f"unsupported OSC argument type: {type(a).__name__}")
    return _osc_string(address) + _osc_string(tags) + bytes(payload)


def _read_osc_string(data: bytes, offset: int) -> Tuple[str, int]:
    end = data.index(b"\x00", offset)
    text = data[offset:end].decode("utf-8", errors="replace")
    padded_end = end + 1
    rem = (padded_end - offset) % 4
    if rem:
        padded_end += 4 - rem
    return text, padded_end


def decode_osc_message(data: bytes) -> Tuple[str, List[object]]:
    """Decode an OSC message into (address, args). Raises ValueError on bad data."""
    if not isinstance(data, (bytes, bytearray)) or len(data) < 4:
        raise ValueError("OSC packet too short")
    data = bytes(data)
    address, off = _read_osc_string(data, 0)
    if not address.startswith("/"):
        raise ValueError(f"invalid OSC address: {address!r}")
    if off >= len(data) or data[off : off + 1] != b",":
        return address, []
    tags, off = _read_osc_string(data, off)
    args: List[object] = []
    for t in tags[1:]:
        if t == "i":
            args.append(struct.unpack_from(">i", data, off)[0])
            off += 4
        elif t == "f":
            args.append(struct.unpack_from(">f", data, off)[0])
            off += 4
        elif t == "d":
            args.append(struct.unpack_from(">d", data, off)[0])
            off += 8
        elif t == "h":
            args.append(struct.unpack_from(">q", data, off)[0])
            off += 8
        elif t == "s":
            s, off = _read_osc_string(data, off)
            args.append(s)
        elif t == "b":
            size = struct.unpack_from(">i", data, off)[0]
            off += 4
            args.append(data[off : off + size])
            off += size + ((4 - size % 4) % 4 if size % 4 else 0)
        elif t == "T":
            args.append(True)
        elif t == "F":
            args.append(False)
        elif t in ("N", "I"):
            args.append(None)
        else:
            raise ValueError(f"unsupported OSC type tag: {t!r}")
    return address, args


# ---------------------------------------------------------------------------
# VMC message builders
# ---------------------------------------------------------------------------
def msg_ok(ok: int = 1) -> bytes:
    return encode_osc_message("/VMC/Ext/OK", int(ok))


def msg_time(t: float) -> bytes:
    return encode_osc_message("/VMC/Ext/T", float(t))


def msg_blend_val(name: str, value: float) -> bytes:
    return encode_osc_message("/VMC/Ext/Blend/Val", str(name), float(value))


def msg_blend_apply() -> bytes:
    return encode_osc_message("/VMC/Ext/Blend/Apply")


def msg_root_pos(name: str, pos: Sequence[float], quat: Sequence[float]) -> bytes:
    px, py, pz = _vec3(pos)
    qx, qy, qz, qw = _quat4(quat)
    return encode_osc_message(
        "/VMC/Ext/Root/Pos", str(name), px, py, pz, qx, qy, qz, qw
    )


def msg_bone_pos(name: str, pos: Sequence[float], quat: Sequence[float]) -> bytes:
    px, py, pz = _vec3(pos)
    qx, qy, qz, qw = _quat4(quat)
    return encode_osc_message(
        "/VMC/Ext/Bone/Pos", str(name), px, py, pz, qx, qy, qz, qw
    )


def _vec3(v: Sequence[float]) -> Tuple[float, float, float]:
    vals = [float(x) if isinstance(x, (int, float)) and math.isfinite(float(x)) else 0.0 for x in list(v)[:3]]
    while len(vals) < 3:
        vals.append(0.0)
    return vals[0], vals[1], vals[2]


def _quat4(q: Sequence[float]) -> Tuple[float, float, float, float]:
    vals = [float(x) if isinstance(x, (int, float)) and math.isfinite(float(x)) else 0.0 for x in list(q)[:4]]
    while len(vals) < 4:
        vals.append(1.0 if len(vals) == 3 else 0.0)
    if all(abs(v) < 1e-12 for v in vals):
        return 0.0, 0.0, 0.0, 1.0
    n = math.sqrt(sum(v * v for v in vals))
    if not math.isfinite(n) or n < 1e-12:
        return 0.0, 0.0, 0.0, 1.0
    return tuple(v / n for v in vals)  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# Delta gate
# ---------------------------------------------------------------------------
@dataclass
class FrameSendReport:
    values_total: int = 0
    values_sent: int = 0
    values_skipped: int = 0
    packets: int = 0
    sent_names: List[str] = field(default_factory=list)


class DeltaGate:
    """변경분만 통과시키는 델타 필터 + 주기적 heartbeat 동기화."""

    def __init__(self, threshold: float = 0.0, heartbeat_s: float = 0.0) -> None:
        self.threshold = max(0.0, float(threshold))
        self.heartbeat_s = max(0.0, float(heartbeat_s))
        self._last_sent: Dict[str, float] = {}
        self._last_time: Dict[str, float] = {}
        self.values_total = 0
        self.values_sent = 0
        self.values_skipped = 0

    def configure(self, threshold: Optional[float] = None, heartbeat_s: Optional[float] = None) -> None:
        if threshold is not None and threshold == threshold and threshold >= 0:
            self.threshold = float(threshold)
        if heartbeat_s is not None and heartbeat_s == heartbeat_s and heartbeat_s >= 0:
            self.heartbeat_s = float(heartbeat_s)

    def reset(self) -> None:
        self._last_sent.clear()
        self._last_time.clear()
        self.values_total = 0
        self.values_sent = 0
        self.values_skipped = 0

    @property
    def saving_percent(self) -> float:
        if self.values_total <= 0:
            return 0.0
        return 100.0 * self.values_skipped / self.values_total

    def filter(self, values: Mapping[str, float], now: float) -> Dict[str, float]:
        out: Dict[str, float] = {}
        th = self.threshold
        hb = self.heartbeat_s
        for name, raw in values.items():
            try:
                v = float(raw)
            except (TypeError, ValueError):
                v = 0.0
            if not math.isfinite(v):
                v = 0.0
            self.values_total += 1
            last = self._last_sent.get(name)
            due_heartbeat = False
            if last is not None and hb > 0.0:
                last_t = self._last_time.get(name, now)
                if now - last_t >= hb or now < last_t:
                    due_heartbeat = True
            if last is None or th <= 0.0 or abs(v - last) >= th or due_heartbeat:
                out[name] = v
                self._last_sent[name] = v
                self._last_time[name] = now
                self.values_sent += 1
            else:
                self.values_skipped += 1
        return out

    def force(self, names: Iterable[str]) -> None:
        for n in names:
            self._last_sent.pop(n, None)
            self._last_time.pop(n, None)


# ---------------------------------------------------------------------------
# VMC sender
# ---------------------------------------------------------------------------
class VmcSender:
    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 39539,
        delta_threshold: float = 0.0,
        heartbeat_s: float = 1.0,
        root_name: str = "Root",
        head_bone: str = "Head",
        sock: Optional[socket.socket] = None,
        send_ok: bool = True,
        send_time: bool = True,
        send_root: bool = True,
        send_bone: bool = True,
    ) -> None:
        self.host = str(host)
        self.port = int(port)
        self.root_name = str(root_name)
        self.head_bone = str(head_bone)
        self.send_ok = bool(send_ok)
        self.send_time = bool(send_time)
        self.send_root = bool(send_root)
        self.send_bone = bool(send_bone)
        self._sock = sock if sock is not None else socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._owns_sock = sock is None
        self._dest = (self.host, self.port)
        self.gate = DeltaGate(delta_threshold, heartbeat_s)
        self.packets_total = 0
        self.frames_total = 0

    def configure(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        delta_threshold: Optional[float] = None,
        heartbeat_s: Optional[float] = None,
    ) -> None:
        if host is not None:
            self.host = str(host)
        if port is not None:
            try:
                self.port = int(port)
            except (TypeError, ValueError):
                pass
        self._dest = (self.host, self.port)
        self.gate.configure(threshold=delta_threshold, heartbeat_s=heartbeat_s)

    def _send(self, packet: bytes) -> None:
        try:
            self._sock.sendto(packet, self._dest)
        except OSError:
            pass  # 수신 측이 없거나 네트워크가 잠깐 끊겨도 트래커는 계속 돈다
        self.packets_total += 1

    def send_frame(
        self,
        blendshapes: Mapping[str, float],
        head_quat: Sequence[float] = (0.0, 0.0, 0.0, 1.0),
        head_pos: Sequence[float] = (0.0, 0.0, 0.0),
        t: float = 0.0,
        face_found: bool = True,
        root_pos: Sequence[float] = (0.0, 0.0, 0.0),
        root_quat: Sequence[float] = (0.0, 0.0, 0.0, 1.0),
    ) -> FrameSendReport:
        report = FrameSendReport(values_total=len(blendshapes))
        if self.send_ok:
            self._send(msg_ok(1 if face_found else 0))
            report.packets += 1
        if self.send_time:
            self._send(msg_time(t))
            report.packets += 1
        sent = self.gate.filter(blendshapes, t) if blendshapes else {}
        report.sent_names = list(sent.keys())
        report.values_sent = len(sent)
        report.values_skipped = report.values_total - report.values_sent
        for name, value in sent.items():
            self._send(msg_blend_val(name, value))
            report.packets += 1
        if blendshapes:
            self._send(msg_blend_apply())
            report.packets += 1
        if self.send_root:
            self._send(msg_root_pos(self.root_name, root_pos, root_quat))
            report.packets += 1
        if self.send_bone:
            self._send(msg_bone_pos(self.head_bone, head_pos, head_quat))
            report.packets += 1
        self.frames_total += 1
        return report

    def reset_gate(self) -> None:
        self.gate.reset()

    def close(self) -> None:
        if self._owns_sock:
            try:
                self._sock.close()
            except OSError:
                pass


# ---------------------------------------------------------------------------
# VRChat OSC sender
# ---------------------------------------------------------------------------
class VrchatOscSender:
    """VRChat OSC (기본 127.0.0.1:9000) 로 `/avatar/parameters/<이름>` float 송출."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 9000,
        prefix: str = "/avatar/parameters/",
        delta_threshold: float = 0.0,
        heartbeat_s: float = 1.0,
        send_face_tracking: bool = True,
        head_range_deg: float = 60.0,
        sock: Optional[socket.socket] = None,
    ) -> None:
        self.host = str(host)
        self.port = int(port)
        self.prefix = _normalize_prefix(prefix)
        self.send_face_tracking = bool(send_face_tracking)
        self.head_range_deg = max(1.0, float(head_range_deg))
        self._sock = sock if sock is not None else socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._owns_sock = sock is None
        self._dest = (self.host, self.port)
        self.gate = DeltaGate(delta_threshold, heartbeat_s)
        self.packets_total = 0
        self.frames_total = 0
        self._last_emotion_id: Optional[int] = None
        self._last_emotion_time: float = -1e9

    def configure(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        prefix: Optional[str] = None,
        delta_threshold: Optional[float] = None,
        heartbeat_s: Optional[float] = None,
        send_face_tracking: Optional[bool] = None,
        head_range_deg: Optional[float] = None,
    ) -> None:
        if host is not None:
            self.host = str(host)
        if port is not None:
            try:
                self.port = int(port)
            except (TypeError, ValueError):
                pass
        if prefix is not None:
            self.prefix = _normalize_prefix(prefix)
        if send_face_tracking is not None:
            self.send_face_tracking = bool(send_face_tracking)
        if head_range_deg is not None:
            try:
                r = float(head_range_deg)
                if r == r and r >= 1.0:
                    self.head_range_deg = r
            except (TypeError, ValueError):
                pass
        self._dest = (self.host, self.port)
        self.gate.configure(threshold=delta_threshold, heartbeat_s=heartbeat_s)

    @staticmethod
    def build_parameter_values(
        blendshapes: Mapping[str, float],
        head_yaw: float = 0.0,
        head_pitch: float = 0.0,
        head_roll: float = 0.0,
        face_found: bool = True,
        head_range_deg: float = 60.0,
        send_face_tracking: bool = True,
    ) -> Dict[str, float]:
        rng = max(1.0, float(head_range_deg))

        def _n(deg: float) -> float:
            try:
                v = float(deg) / rng
            except (TypeError, ValueError):
                return 0.0
            if not math.isfinite(v):
                return 0.0
            return max(-1.0, min(1.0, v))

        out: Dict[str, float] = {
            "HeadYaw": _n(head_yaw),
            "HeadPitch": _n(head_pitch),
            "HeadRoll": _n(head_roll),
        }
        for name, value in blendshapes.items():
            try:
                v = float(value)
            except (TypeError, ValueError):
                v = 0.0
            if not math.isfinite(v):
                v = 0.0
            out[vrchat_param_name(str(name))] = max(0.0, min(1.0, v))
        if send_face_tracking:
            out["FaceTracking"] = 1.0 if face_found else 0.0
        return out

    def _send(self, packet: bytes) -> None:
        try:
            self._sock.sendto(packet, self._dest)
        except OSError:
            pass
        self.packets_total += 1

    def send_frame(
        self,
        blendshapes: Mapping[str, float],
        head_yaw: float = 0.0,
        head_pitch: float = 0.0,
        head_roll: float = 0.0,
        t: float = 0.0,
        face_found: bool = True,
    ) -> FrameSendReport:
        values = self.build_parameter_values(
            blendshapes,
            head_yaw=head_yaw,
            head_pitch=head_pitch,
            head_roll=head_roll,
            face_found=face_found,
            head_range_deg=self.head_range_deg,
            send_face_tracking=self.send_face_tracking,
        )
        report = FrameSendReport(values_total=len(values))
        sent = self.gate.filter(values, t)
        report.sent_names = list(sent.keys())
        report.values_sent = len(sent)
        report.values_skipped = report.values_total - report.values_sent
        for name, value in sent.items():
            self._send(encode_osc_message(self.prefix + name, float(value)))
            report.packets += 1
        self.frames_total += 1
        return report

    def send_emotion(self, emotion_id: int, now: float = 0.0, heartbeat_s: Optional[float] = None) -> int:
        """`/avatar/parameters/EmotionId` (int 0~8) 를 변경 시/하트비트에만 송신. 송신 패킷 수 반환."""
        try:
            eid = int(emotion_id)
        except (TypeError, ValueError):
            return 0
        hb = self.gate.heartbeat_s if heartbeat_s is None else float(heartbeat_s)
        last_t = self._last_emotion_time
        due = (self._last_emotion_id != eid) or (hb > 0.0 and (now - last_t >= hb or now < last_t))
        if not due:
            return 0
        self._send(encode_osc_message(self.prefix + "EmotionId", int(eid)))
        self._last_emotion_id = eid
        self._last_emotion_time = float(now)
        return 1

    def reset_gate(self) -> None:
        self.gate.reset()
        self._last_emotion_id = None
        self._last_emotion_time = -1e9

    def close(self) -> None:
        if self._owns_sock:
            try:
                self._sock.close()
            except OSError:
                pass


def vrchat_param_name(name: str) -> str:
    """ARKit 블렌드셰이프 이름 → VRChat 파라미터 이름 (EyeBlinkLeft, JawOpen …)."""
    special = {"FaceTracking", "HeadYaw", "HeadPitch", "HeadRoll", "EmotionId"}
    if name in special or not name:
        return name
    return name[0].upper() + name[1:]


def _normalize_prefix(prefix: str) -> str:
    p = str(prefix or "/avatar/parameters/").strip()
    if not p.startswith("/"):
        p = "/" + p
    if not p.endswith("/"):
        p += "/"
    return p


# ---------------------------------------------------------------------------
# JSON over UDP (선택)
# ---------------------------------------------------------------------------
class JsonUdpSender:
    def __init__(self, host: str = "127.0.0.1", port: int = 39540, sock: Optional[socket.socket] = None) -> None:
        self.host = str(host)
        self.port = int(port)
        self._sock = sock if sock is not None else socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._owns_sock = sock is None
        self._dest = (self.host, self.port)
        self.packets_total = 0

    def configure(self, host: Optional[str] = None, port: Optional[int] = None) -> None:
        if host is not None:
            self.host = str(host)
        if port is not None:
            try:
                self.port = int(port)
            except (TypeError, ValueError):
                pass
        self._dest = (self.host, self.port)

    def send(self, payload: Mapping[str, object]) -> int:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        try:
            self._sock.sendto(body, self._dest)
        except OSError:
            pass
        self.packets_total += 1
        return len(body)

    def close(self) -> None:
        if self._owns_sock:
            try:
                self._sock.close()
            except OSError:
                pass


def make_udp_receiver(host: str = "127.0.0.1", timeout: float = 0.5) -> Tuple[socket.socket, int]:
    """테스트용: 로컬 임시 포트로 바인딩된 UDP 소켓과 포트 번호를 돌려준다."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((host, 0))
    sock.settimeout(timeout)
    return sock, sock.getsockname()[1]


def utc_now() -> float:
    return time.monotonic()
