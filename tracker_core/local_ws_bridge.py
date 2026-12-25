"""로컬 WebSocket 브리지 (순수 stdlib RFC 6455) — 3D VRM 웹 스테이지(`docs/vrm-stage.html`)로
트래킹 프레임(JSON)을 실시간 전송한다.

* 외부 `websockets` 패키지 불필요 — `hashlib`/`base64`/`socket`/`struct`만 사용.
* 기본 주소 `ws://127.0.0.1:39540` (TCP). JSON UDP(39540/UDP)와는 프로토콜이 달라 공존한다.
* 프로토콜: HTTP Upgrade(`Sec-WebSocket-Key`) → `101 Switching Protocols`
  → 서버→클라이언트 텍스트 프레임(JSON, unmasked) / 클라이언트 close·ping 처리.
"""

from __future__ import annotations

import base64
import hashlib
import json
import socket
import struct
import threading
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
OP_TEXT = 0x1
OP_CLOSE = 0x8
OP_PING = 0x9
OP_PONG = 0xA


# ---------------------------------------------------------------------------
# RFC 6455 primitives (pure functions — unit tested)
# ---------------------------------------------------------------------------
def compute_accept_key(sec_websocket_key: str) -> str:
    """`Sec-WebSocket-Accept` = base64(sha1(key + GUID))."""
    digest = hashlib.sha1((str(sec_websocket_key).strip() + WS_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def build_handshake_response(sec_websocket_key: str) -> bytes:
    accept = compute_accept_key(sec_websocket_key)
    return (
        "HTTP/1.1 101 Switching Protocols\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Accept: {accept}\r\n"
        "\r\n"
    ).encode("ascii")


def parse_http_request(raw: bytes) -> Tuple[str, str, Dict[str, str]]:
    """Parse an HTTP/1.1 request head into (method, path, {lower-header: value})."""
    text = raw.decode("iso-8859-1", errors="replace")
    head = text.split("\r\n\r\n", 1)[0]
    lines = head.split("\r\n")
    if not lines or not lines[0]:
        raise ValueError("empty HTTP request")
    parts = lines[0].split(" ")
    if len(parts) < 2:
        raise ValueError("malformed request line")
    method, path = parts[0], parts[1]
    headers: Dict[str, str] = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    return method, path, headers


def encode_frame(payload: bytes, opcode: int = OP_TEXT, fin: bool = True) -> bytes:
    """Server→client frame (unmasked). Supports 7-bit / 16-bit / 64-bit lengths."""
    if isinstance(payload, str):
        payload = payload.encode("utf-8")
    b0 = (0x80 if fin else 0x00) | (opcode & 0x0F)
    n = len(payload)
    if n < 126:
        header = bytes([b0, n])
    elif n < 65536:
        header = bytes([b0, 126]) + struct.pack(">H", n)
    else:
        header = bytes([b0, 127]) + struct.pack(">Q", n)
    return header + payload


def encode_text_frame(text: str) -> bytes:
    return encode_frame(text.encode("utf-8"), OP_TEXT)


def decode_client_frame(buf: bytes) -> Optional[Tuple[int, bytes, int]]:
    """Decode one masked client frame from buf.

    Returns (opcode, payload, consumed) or None if more bytes are needed.
    Raises ValueError on protocol violations.
    """
    if len(buf) < 2:
        return None
    b0, b1 = buf[0], buf[1]
    opcode = b0 & 0x0F
    masked = (b1 & 0x80) != 0
    length = b1 & 0x7F
    off = 2
    if length == 126:
        if len(buf) < 4:
            return None
        length = struct.unpack_from(">H", buf, 2)[0]
        off = 4
    elif length == 127:
        if len(buf) < 10:
            return None
        length = struct.unpack_from(">Q", buf, 2)[0]
        off = 10
    if length > 1 << 20:
        raise ValueError("frame too large")
    mask_key = b""
    if masked:
        if len(buf) < off + 4:
            return None
        mask_key = buf[off : off + 4]
        off += 4
    if len(buf) < off + length:
        return None
    payload = bytearray(buf[off : off + length])
    if masked:
        for i in range(length):
            payload[i] ^= mask_key[i % 4]
    return opcode, bytes(payload), off + length


# ---------------------------------------------------------------------------
# Payload helpers
# ---------------------------------------------------------------------------
def validate_bridge_payload(payload: Mapping[str, Any]) -> List[str]:
    """브리지 JSON 프레임 스키마 검증 (빈 리스트=통과)."""
    errors: List[str] = []
    if not isinstance(payload, Mapping):
        return ["payload must be a mapping"]
    ptype = payload.get("type")
    if ptype not in ("hello", "frame"):
        errors.append("type must be 'hello' or 'frame'")
    if ptype == "frame":
        if not isinstance(payload.get("found"), bool):
            errors.append("found must be bool")
        for k in ("emotion", "sprite_key"):
            if not isinstance(payload.get(k), str):
                errors.append(f"{k} must be str")
        if isinstance(payload.get("emotion_id"), bool) or not isinstance(payload.get("emotion_id"), int):
            errors.append("emotion_id must be int")
        head = payload.get("head")
        if not isinstance(head, Mapping):
            errors.append("head must be an object")
        else:
            q = head.get("quat")
            if not (isinstance(q, list) and len(q) == 4 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in q)):
                errors.append("head.quat must be a 4-number list")
            for k in ("yaw", "pitch", "roll"):
                if not isinstance(head.get(k), (int, float)) or isinstance(head.get(k), bool):
                    errors.append(f"head.{k} must be number")
        bs = payload.get("blendshapes")
        if not isinstance(bs, Mapping):
            errors.append("blendshapes must be an object")
        else:
            for k, v in bs.items():
                if not isinstance(k, str) or isinstance(v, bool) or not isinstance(v, (int, float)):
                    errors.append(f"blendshapes[{k!r}] must be a number")
                    break
        ox = payload.get("openxr")
        if ox is not None and not isinstance(ox, Mapping):
            errors.append("openxr must be an object or null")
    elif ptype == "hello":
        if not isinstance(payload.get("app"), str):
            errors.append("app must be str")
    return errors


def make_hello_payload(version: str = "1.0.0", quality: str = "standard", blendshape_set: str = "arkit") -> Dict[str, Any]:
    return {
        "type": "hello",
        "app": "vtube-face-tracker-pc",
        "version": str(version),
        "protocol": 1,
        "quality": str(quality),
        "blendshape_set": str(blendshape_set),
    }


# ---------------------------------------------------------------------------
# Server
# ---------------------------------------------------------------------------
class _Client:
    __slots__ = ("sock", "addr", "alive")

    def __init__(self, sock: socket.socket, addr) -> None:
        self.sock = sock
        self.addr = addr
        self.alive = True


class BridgeServer:
    """Threaded TCP WebSocket server broadcasting the latest frame (latest-wins)."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 39540,
        hello_factory: Optional[Callable[[], Dict[str, Any]]] = None,
        max_fps: float = 60.0,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.host = str(host)
        self.port = int(port)
        self.hello_factory = hello_factory or (lambda: make_hello_payload())
        self.max_fps = max(1.0, float(max_fps))
        self.on_status = on_status
        self._srv: Optional[socket.socket] = None
        self._accept_thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._cond = threading.Condition()
        self._seq = 0
        self._latest_text: Optional[str] = None
        self._clients: List[_Client] = []
        self._threads: List[threading.Thread] = []
        self.frames_sent = 0
        self.clients_served = 0
        self.last_error: Optional[str] = None
        self.running = False

    def _status(self, text: str) -> None:
        cb = self.on_status
        if cb is not None:
            try:
                cb(text)
            except Exception:
                pass

    @property
    def client_count(self) -> int:
        with self._cond:
            return len(self._clients)

    def start(self) -> bool:
        if self.running:
            return True
        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind((self.host, self.port))
            srv.listen(8)
            srv.settimeout(0.5)
        except OSError as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            self._status(f"브리지 포트 {self.port} 사용 불가 — {self.last_error}")
            try:
                srv.close()
            except Exception:
                pass
            return False
        self._srv = srv
        self._stop.clear()
        self.running = True
        self._accept_thread = threading.Thread(target=self._accept_loop, name="ws-bridge-accept", daemon=True)
        self._accept_thread.start()
        self._status(f"3D 스테이지 브리지 대기 중 — ws://{self.host}:{self.port}")
        return True

    def stop(self) -> None:
        self._stop.set()
        with self._cond:
            self._cond.notify_all()
            clients = list(self._clients)
        for c in clients:
            try:
                c.sock.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            try:
                c.sock.close()
            except Exception:
                pass
        srv = self._srv
        self._srv = None
        if srv is not None:
            try:
                srv.close()
            except Exception:
                pass
        t = self._accept_thread
        if t is not None and t.is_alive():
            t.join(timeout=1.5)
        self._accept_thread = None
        self.running = False
        self._status("브리지 중지됨")

    def publish(self, payload: Mapping[str, Any]) -> None:
        """Store latest frame (JSON text) and wake clients."""
        try:
            text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        except (TypeError, ValueError):
            return
        with self._cond:
            self._latest_text = text
            self._seq += 1
            self._cond.notify_all()

    # -- internals ------------------------------------------------------
    def _accept_loop(self) -> None:
        srv = self._srv
        while not self._stop.is_set() and srv is not None:
            try:
                conn, addr = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            t = threading.Thread(target=self._serve_client, args=(conn, addr), name="ws-bridge-client", daemon=True)
            t.start()
            self._threads = [x for x in self._threads if x.is_alive()] + [t]

    def _serve_client(self, conn: socket.socket, addr) -> None:
        client = _Client(conn, addr)
        try:
            conn.settimeout(2.0)
            req = b""
            while b"\r\n\r\n" not in req and len(req) < 16384:
                chunk = conn.recv(4096)
                if not chunk:
                    conn.close()
                    return
                req += chunk
            _method, _path, headers = parse_http_request(req)
            key = headers.get("sec-websocket-key")
            if not key or headers.get("upgrade", "").lower() != "websocket":
                conn.sendall(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
                conn.close()
                return
            conn.sendall(build_handshake_response(key))
            hello = json.dumps(self.hello_factory(), ensure_ascii=False, separators=(",", ":"))
            conn.sendall(encode_text_frame(hello))
            conn.settimeout(0.05)
        except Exception as exc:
            self.last_error = f"handshake: {type(exc).__name__}: {exc}"
            try:
                conn.close()
            except Exception:
                pass
            return

        with self._cond:
            self._clients.append(client)
            self.clients_served += 1
            self._cond.notify_all()
        self._status(f"3D 스테이지 연결됨 ({self.client_count}개 창)")
        last_seq = 0
        min_interval = 1.0 / self.max_fps
        try:
            while not self._stop.is_set() and client.alive:
                with self._cond:
                    if self._seq == last_seq:
                        self._cond.wait(timeout=0.1)
                    text = self._latest_text
                    seq = self._seq
                if text is not None and seq != last_seq:
                    conn.sendall(encode_text_frame(text))
                    last_seq = seq
                    self.frames_sent += 1
                    time.sleep(min_interval)
                # drain client control frames (close / ping)
                try:
                    data = conn.recv(4096)
                except socket.timeout:
                    data = b""
                except OSError:
                    break
                if data == b"":
                    continue
                if data:
                    try:
                        parsed = decode_client_frame(data)
                    except ValueError:
                        parsed = (OP_CLOSE, b"", len(data))
                    if parsed is not None:
                        opcode, payload, _used = parsed
                        if opcode == OP_CLOSE:
                            try:
                                conn.sendall(encode_frame(b"", OP_CLOSE))
                            except Exception:
                                pass
                            break
                        if opcode == OP_PING:
                            try:
                                conn.sendall(encode_frame(payload, OP_PONG))
                            except Exception:
                                break
        except (OSError, BrokenPipeError, ConnectionResetError):
            pass
        finally:
            client.alive = False
            with self._cond:
                if client in self._clients:
                    self._clients.remove(client)
                self._cond.notify_all()
            try:
                conn.close()
            except Exception:
                pass
            self._status(f"3D 스테이지 연결 종료 ({self.client_count}개 남음)")

    def snapshot(self) -> Dict[str, Any]:
        return {
            "running": self.running,
            "host": self.host,
            "port": self.port,
            "clients": self.client_count,
            "frames_sent": self.frames_sent,
            "clients_served": self.clients_served,
            "last_error": self.last_error,
        }
