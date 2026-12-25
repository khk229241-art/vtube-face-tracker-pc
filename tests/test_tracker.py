#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""vtube-face-tracker-pc 단위·통합 테스트 (stdlib unittest).

실행:  python tests/test_tracker.py      (또는 python -m unittest discover -s tests)
"""

from __future__ import annotations

import base64
import io
import json
import math
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tracker_core import performance as perf  # noqa: E402
from tracker_core.avatar_studio import (  # noqa: E402
    ALL_12_IDS,
    BASIC_4_IDS,
    AvatarStudioConfig,
    EMOTION_8_IDS,
    ImageGenError,
    app_choices,
    generate_images,
    generate_prompt_set,
    get_avatar_app,
    inspect_vrm_file,
    list_avatar_apps,
    make_solid_png,
    package_pngtuber_pack,
    parse_image_response,
    validate_custom_app_path,
    vrm_report_summary,
)
from tracker_core.builtin_pngtuber_stage import (  # noqa: E402
    STAGE_BACKGROUNDS,
    SpriteLibrary,
    background_color,
    background_label,
    compute_bounce_offset,
    resolve_sprite_key,
    vector_character_shapes,
)
from tracker_core.calibrator import Calibrator  # noqa: E402
from tracker_core.config import TrackerSettings, load_config, save_config  # noqa: E402
from tracker_core.diagnostic_log import (  # noqa: E402
    collect_diagnostics,
    mask_secrets,
    mask_settings_dict,
    write_diagnostic_log,
)
from tracker_core.emotion_engine import (  # noqa: E402
    EMOTIONS,
    EMOTION_TO_VMC,
    EmotionEngine,
    VMC_EMOTION_BLEND_NAMES,
)
from tracker_core.engine_mediapipe import BaseEngine, FaceResult, MockEngine  # noqa: E402
from tracker_core.frame_interpolator import FrameInterpolator  # noqa: E402
from tracker_core.local_ws_bridge import (  # noqa: E402
    BridgeServer,
    decode_client_frame,
    encode_frame,
    encode_text_frame,
    make_hello_payload,
    validate_bridge_payload,
)
from tracker_core.local_ws_bridge import compute_accept_key, build_handshake_response  # noqa: E402
from tracker_core.one_euro_filter import OneEuroFilter, OneEuroFilterVec  # noqa: E402
from tracker_core.openxr_arkit_mapper import (  # noqa: E402
    ARKIT_52,
    OPENXR_68,
    OPENXR_ONLY,
    arkit_to_openxr,
    openxr_to_arkit,
    validate_tables,
)
from tracker_core.osc_vmc_sender import (  # noqa: E402
    DeltaGate,
    JsonUdpSender,
    VmcSender,
    VrchatOscSender,
    decode_osc_message,
    encode_osc_message,
    make_udp_receiver,
    msg_blend_apply,
    msg_blend_val,
    msg_bone_pos,
    msg_root_pos,
)
from tracker_core.pipeline import TrackerPipeline  # noqa: E402
from tracker_core.pose_math import euler_from_matrix, quat_from_euler, quat_normalize  # noqa: E402
from tracker_core.safe_updater import (  # noqa: E402
    apply_update_zip,
    classify,
    is_protected,
    parse_release,
    pick_zip_asset,
    sha256_bytes,
    update_tracker,
)
from tracker_core.self_heal import apply_fixes, run_checks, suggest_port  # noqa: E402
from tracker_core.vts_ws_client import (  # noqa: E402
    build_authentication_request,
    build_authentication_token_request,
    build_inject_parameter_data_request,
    build_input_parameter_list_request,
    compute_vts_normalized,
    map_normalized_to_bounds,
    parse_parameter_bounds,
    validate_inject_request,
)


# ===========================================================================
# 1. One-Euro Filter
# ===========================================================================
class TestOneEuroFilter(unittest.TestCase):
    def test_spike_noise_suppression(self):
        f = OneEuroFilter(min_cutoff=1.5, beta=0.0, d_cutoff=1.0)
        rng = random_lcg(seed=7)
        raw = [0.5 + (0.1 if i % 2 else -0.1) + (rng() - 0.5) * 0.05 for i in range(180)]
        out = [f(v, 1 / 60) for v in raw]
        tail_raw = raw[60:]
        tail_out = out[60:]

        def std(xs):
            m = sum(xs) / len(xs)
            return math.sqrt(sum((x - m) ** 2 for x in xs) / len(xs))

        self.assertLess(std(tail_out), std(tail_raw) * 0.45)

    def test_fast_movement_tracking(self):
        fast = OneEuroFilter(min_cutoff=1.0, beta=1.5, d_cutoff=1.0)
        slow = OneEuroFilter(min_cutoff=1.0, beta=0.0, d_cutoff=1.0)
        out_fast = [fast(0.0, 1 / 60) for _ in range(3)]
        out_slow = [slow(0.0, 1 / 60) for _ in range(3)]
        for _ in range(12):
            out_fast.append(fast(1.0, 1 / 60))
            out_slow.append(slow(1.0, 1 / 60))
        self.assertGreater(out_fast[-1], 0.85)          # beta 가 큰 필터가 훨씬 빠르게 추종
        self.assertGreater(out_fast[-1], out_slow[-1] + 0.3)

    def test_nan_inf_bad_dt_guards(self):
        f = OneEuroFilter(min_cutoff=1.0, beta=0.02, d_cutoff=1.0)
        self.assertEqual(f(float("nan"), 1 / 60), 0.0)
        self.assertEqual(f(float("inf"), 1 / 60), 0.0)
        good = f(0.4, 1 / 60)
        self.assertTrue(math.isfinite(good))
        self.assertEqual(f(float("nan"), 1 / 60), good)   # NaN → 마지막 정상값 유지
        self.assertEqual(f(float("-inf"), 1 / 60), good)
        for dt in (0.0, -1.0, float("nan"), float("inf"), None, 1e9):
            y = f(0.6, dt)
            self.assertTrue(math.isfinite(y))
        self.assertLess(f(0.5, 1 / 60), 1.0)
        vec = OneEuroFilterVec(1.0, 0.02)
        out = vec({"a": 0.5, "b": float("nan")}, 1 / 60)
        self.assertTrue(math.isfinite(out["a"]) and math.isfinite(out["b"]))
        vec.prune({"a"})
        self.assertIn("a", vec._filters)
        self.assertNotIn("b", vec._filters)


def random_lcg(seed: int):
    state = [seed & 0xFFFFFFFF]

    def nxt():
        state[0] = (1103515245 * state[0] + 12345) & 0x7FFFFFFF
        return state[0] / float(0x7FFFFFFF)

    return nxt


# ===========================================================================
# 2. Calibrator
# ===========================================================================
class TestCalibrator(unittest.TestCase):
    def test_neutral_offset_removal(self):
        cal = Calibrator()
        cal.capture_neutral([(6.0, -4.0, 3.0)] * 10, [{"mouthSmileLeft": 0.1}] * 10)
        self.assertEqual(cal.apply_head(6.0, -4.0, 3.0), (0.0, 0.0, 0.0))
        y, p, r = cal.apply_head(16.0, -4.0, 3.0)
        self.assertAlmostEqual(y, 10.0, places=6)
        self.assertAlmostEqual(p, 0.0, places=6)
        self.assertAlmostEqual(r, 0.0, places=6)
        self.assertTrue(cal.is_calibrated)

    def test_sensitivity_deadzone_clamp(self):
        cal = Calibrator(deadzone=0.05)
        self.assertEqual(cal.apply_blend("jawOpen", 0.04), 0.0)       # 데드존 이하 → 0
        self.assertAlmostEqual(cal.apply_blend("jawOpen", 0.55), 0.5 / 0.95, places=6)  # (0.55-0.05)/0.95
        self.assertEqual(cal.apply_blend("jawOpen", 2.0), 1.0)        # 클램프
        self.assertEqual(cal.apply_blend("jawOpen", -0.5), 0.0)
        self.assertAlmostEqual(cal.apply_blend("jawOpen", 0.525, sensitivity=2.0, deadzone=0.0), 1.0, places=6)
        # head sensitivity / deadzone / limit
        y, _, _ = cal.apply_head(20.0, 0.0, 0.0, sensitivity=0.5, deadzone_deg=2.0, limit_deg=30.0)
        self.assertAlmostEqual(y, 8.0, places=6)
        y2, _, _ = cal.apply_head(1.5, 0.0, 0.0, deadzone_deg=2.0)
        self.assertEqual(y2, 0.0)
        y3, _, _ = cal.apply_head(500.0, 0.0, 0.0)
        self.assertEqual(y3, 60.0)

    def test_roundtrip_dict(self):
        cal = Calibrator(blend_sensitivity=1.3)
        cal.capture_neutral([(2.0, 1.0, -1.0)], [{"a": 0.2}])
        cal2 = Calibrator.from_dict(cal.to_dict())
        self.assertEqual(cal2.head_offsets, cal.head_offsets)
        self.assertEqual(cal2.blend_neutral, cal.blend_neutral)
        self.assertAlmostEqual(cal2.apply_blend("a", 0.7, deadzone=0.0), cal.apply_blend("a", 0.7, deadzone=0.0))
        cal.reset()
        self.assertFalse(cal.is_calibrated)


# ===========================================================================
# 3. OpenXR <-> ARKit mapper
# ===========================================================================
class TestOpenXrArkitMapper(unittest.TestCase):
    def test_tables_valid(self):
        validate_tables()
        self.assertEqual(len(ARKIT_52), 52)
        self.assertEqual(len(OPENXR_68), 68)
        self.assertEqual(len(OPENXR_ONLY), 10)
        self.assertIn("tongue_out", OPENXR_68)
        self.assertIn("dimpler_l", OPENXR_68)
        self.assertIn("eyes_closed_l", OPENXR_68)

    def test_openxr_to_arkit(self):
        out = openxr_to_arkit(
            {
                "brow_lowerer_l": 0.8,
                "lip_corner_puller_r": 0.6,
                "lip_funneler_lt": 1.0,
                "lip_funneler_lb": 1.0,
                "lip_funneler_rt": 1.0,
                "lip_funneler_rb": 1.0,
                "cheek_puff_l": 0.9,
                "cheek_puff_r": 0.9,
                "eyes_look_left_l": 0.7,
                "eyes_look_right_l": 0.4,
                "tongue_out": 0.5,
                "cheek_suck_l": 1.0,  # ARKit 대응 없음 → 무시
            }
        )
        self.assertEqual(len(out), 52)
        self.assertAlmostEqual(out["browDownLeft"], 0.8)
        self.assertAlmostEqual(out["mouthSmileRight"], 0.6)
        self.assertAlmostEqual(out["mouthFunnel"], 1.0)
        self.assertAlmostEqual(out["cheekPuff"], 0.9)
        self.assertAlmostEqual(out["eyeLookOutLeft"], 0.7)
        self.assertAlmostEqual(out["eyeLookInLeft"], 0.4)
        self.assertAlmostEqual(out["tongueOut"], 0.5)
        self.assertEqual(out["jawOpen"], 0.0)

    def test_arkit_to_openxr(self):
        out = arkit_to_openxr(
            {
                "mouthSmileLeft": 0.6,
                "browInnerUp": 0.4,
                "eyeBlinkLeft": 0.9,
                "mouthFunnel": 0.5,
                "eyeLookInLeft": 0.3,
                "eyeLookOutRight": 0.2,
                "cheekPuff": 0.8,
            }
        )
        self.assertEqual(len(out), 68)
        self.assertAlmostEqual(out["lip_corner_puller_l"], 0.6)
        self.assertAlmostEqual(out["inner_brow_raiser_l"], 0.4)
        self.assertAlmostEqual(out["inner_brow_raiser_r"], 0.4)
        self.assertAlmostEqual(out["eyes_closed_l"], 0.9)
        for k in ("lip_funneler_lt", "lip_funneler_lb", "lip_funneler_rt", "lip_funneler_rb"):
            self.assertAlmostEqual(out[k], 0.5)
        self.assertAlmostEqual(out["eyes_look_right_l"], 0.3)   # left eye look in = look right (OpenXR)
        self.assertAlmostEqual(out["eyes_look_right_r"], 0.2)
        self.assertAlmostEqual(out["cheek_puff_l"], 0.8)
        self.assertEqual(out["cheek_suck_l"], 0.0)
        self.assertEqual(out["tongue_up"], 0.0)

    def test_missing_keys_zero_and_clamp(self):
        a = openxr_to_arkit({})
        self.assertEqual(len(a), 52)
        self.assertTrue(all(v == 0.0 for v in a.values()))
        o = arkit_to_openxr({})
        self.assertEqual(len(o), 68)
        self.assertTrue(all(v == 0.0 for v in o.values()))
        clamped = arkit_to_openxr({"jawOpen": 5.0, "mouthSmileLeft": float("nan")})
        self.assertEqual(clamped["jaw_drop"], 1.0)
        self.assertEqual(clamped["lip_corner_puller_l"], 0.0)

    def test_pose_math(self):
        q = quat_from_euler(90.0, 0.0, 0.0)
        self.assertAlmostEqual(q[1], math.sin(math.radians(45)), places=6)
        self.assertAlmostEqual(q[3], math.cos(math.radians(45)), places=6)
        n = quat_normalize((0, 0, 0, 0))
        self.assertEqual(n, (0.0, 0.0, 0.0, 1.0))
        self.assertEqual(euler_from_matrix([[1, 0, 0], [0, 1, 0], [0, 0, 1]]), (0.0, 0.0, 0.0))


# ===========================================================================
# 4. OSC / VMC / VRChat / DeltaGate (real loopback sockets)
# ===========================================================================
def drain_udp(sock, timeout=0.25):
    msgs = []
    sock.settimeout(timeout)
    while True:
        try:
            data, _addr = sock.recvfrom(65536)
        except socket.timeout:
            break
        msgs.append(decode_osc_message(data))
    return msgs


def drain_udp_nowait(sock):
    msgs = []
    sock.setblocking(False)
    try:
        while True:
            try:
                data, _addr = sock.recvfrom(65536)
            except BlockingIOError:
                break
            msgs.append(decode_osc_message(data))
    finally:
        sock.setblocking(True)
    return msgs


class TestOscVmc(unittest.TestCase):
    def test_osc_encode_decode(self):
        pkt = encode_osc_message("/abc/def", "hello", 0.25, 7)
        addr, args = decode_osc_message(pkt)
        self.assertEqual(addr, "/abc/def")
        self.assertEqual(args[0], "hello")
        self.assertAlmostEqual(args[1], 0.25, places=6)
        self.assertEqual(args[2], 7)
        self.assertEqual(len(pkt) % 4, 0)
        self.assertEqual(decode_osc_message(msg_blend_val("EyeBlinkLeft", 0.5)), ("/VMC/Ext/Blend/Val", ["EyeBlinkLeft", 0.5]))
        self.assertEqual(decode_osc_message(msg_blend_apply()), ("/VMC/Ext/Blend/Apply", []))
        a, args = decode_osc_message(msg_root_pos("Root", (1, 2, 3), (0, 0, 0, 1)))
        self.assertEqual(a, "/VMC/Ext/Root/Pos")
        self.assertEqual(args[0], "Root")
        self.assertEqual(len(args), 8)
        a2, args2 = decode_osc_message(msg_bone_pos("Head", (0, 1, 0), (0, 0.1, 0, 0.99)))
        self.assertEqual(a2, "/VMC/Ext/Bone/Pos")
        self.assertEqual(args2[0], "Head")

    def test_vmc_sender_loopback(self):
        rx, port = make_udp_receiver()
        try:
            sender = VmcSender(port=port, delta_threshold=0.0, heartbeat_s=1.0)
            rep = sender.send_frame(
                {"eyeBlinkLeft": 0.5, "jawOpen": 0.25},
                head_quat=quat_from_euler(10.0, 5.0, 0.0),
                t=1.0,
                face_found=True,
            )
            msgs = drain_udp(rx)
            addresses = [m[0] for m in msgs]
            self.assertIn("/VMC/Ext/Blend/Val", addresses)
            self.assertIn("/VMC/Ext/Blend/Apply", addresses)
            self.assertIn("/VMC/Ext/Root/Pos", addresses)
            self.assertIn("/VMC/Ext/Bone/Pos", addresses)
            self.assertIn("/VMC/Ext/OK", addresses)
            vals = {m[1][0]: round(m[1][1], 4) for m in msgs if m[0] == "/VMC/Ext/Blend/Val"}
            self.assertEqual(vals, {"eyeBlinkLeft": 0.5, "jawOpen": 0.25})
            apply_idx = addresses.index("/VMC/Ext/Blend/Apply")
            last_val_idx = max(i for i, a in enumerate(addresses) if a == "/VMC/Ext/Blend/Val")
            self.assertLess(last_val_idx, apply_idx)  # Apply는 모든 Val 뒤에
            bone = [m for m in msgs if m[0] == "/VMC/Ext/Bone/Pos"][0][1]
            self.assertEqual(bone[0], "Head")
            q = bone[4:8]
            self.assertAlmostEqual(sum(v * v for v in q), 1.0, places=4)
            self.assertEqual(rep.packets, 7)
            self.assertEqual(rep.values_sent, 2)
            sender.close()
        finally:
            rx.close()

    def test_delta_gate_saves_packets_when_static(self):
        gate = DeltaGate(threshold=0.02, heartbeat_s=1.0)
        bl = {f"s{i}": 0.5 for i in range(20)}
        sent_total = 0
        for i in range(60):  # 1초(60Hz) 정지 상태
            sent = gate.filter(bl, i / 60.0)
            sent_total += len(sent)
        self.assertEqual(gate.values_total, 1200)
        self.assertEqual(sent_total, 20)  # 첫 프레임만 전송
        self.assertGreaterEqual(gate.saving_percent, 98.0)
        # heartbeat 1초 경과 → 강제 재전송
        again = gate.filter(bl, 1.0)
        self.assertEqual(len(again), 20)
        # 값 변화가 임계값 이상이면 전송
        bl2 = dict(bl)
        bl2["s0"] = 0.55
        self.assertEqual(set(gate.filter(bl2, 1.01).keys()), {"s0"})
        # 임계값 미만 변화는 스킵
        bl3 = dict(bl2)
        bl3["s1"] = 0.505
        self.assertEqual(gate.filter(bl3, 1.02), {})

    def test_vmc_delta_saving_rate_loopback(self):
        rx, port = make_udp_receiver()
        try:
            sender = VmcSender(port=port, delta_threshold=0.025, heartbeat_s=1.0)
            blends = {"eyeBlinkLeft": 0.4, "jawOpen": 0.3, "mouthSmileLeft": 0.6}
            for i in range(30):
                sender.send_frame(blends, t=i / 60.0)
            self.assertEqual(sender.gate.values_sent, 3)
            self.assertEqual(sender.gate.values_total, 90)
            self.assertAlmostEqual(sender.gate.saving_percent, 96.666, places=2)
            drain_udp(rx)
            sender.close()
        finally:
            rx.close()

    def test_vrchat_osc_loopback(self):
        rx, port = make_udp_receiver()
        try:
            sender = VrchatOscSender(port=port, delta_threshold=0.01, heartbeat_s=1.0)
            rep = sender.send_frame({"eyeBlinkLeft": 0.0, "jawOpen": 0.5}, head_yaw=30.0, head_pitch=-15.0, head_roll=0.0, t=0.0)
            p1 = sender.send_emotion(1, 0.0)
            self.assertEqual(p1, 1)
            self.assertEqual(sender.send_emotion(1, 0.01), 0)  # 같은 값 → 스킵
            self.assertEqual(sender.send_emotion(2, 0.02), 1)  # 감정 변경 → 전송
            msgs = drain_udp(rx)
            by_addr = {}
            for addr, args in msgs:
                by_addr.setdefault(addr, []).append(args)
            self.assertIn("/avatar/parameters/HeadYaw", by_addr)
            self.assertAlmostEqual(by_addr["/avatar/parameters/HeadYaw"][0][0], 0.5, places=5)
            self.assertAlmostEqual(by_addr["/avatar/parameters/HeadPitch"][0][0], -0.25, places=5)
            self.assertAlmostEqual(by_addr["/avatar/parameters/HeadRoll"][0][0], 0.0, places=5)
            self.assertIn("/avatar/parameters/EyeBlinkLeft", by_addr)
            self.assertAlmostEqual(by_addr["/avatar/parameters/JawOpen"][0][0], 0.5, places=5)
            self.assertAlmostEqual(by_addr["/avatar/parameters/FaceTracking"][0][0], 1.0, places=5)
            self.assertEqual(by_addr["/avatar/parameters/EmotionId"], [[1], [2]])
            self.assertEqual(rep.values_total, 6)  # Head 3 + blendshapes 2 + FaceTracking 1
            sender.close()
        finally:
            rx.close()

    def test_json_udp(self):
        rx, port = make_udp_receiver()
        try:
            s = JsonUdpSender(port=port)
            s.send({"a": 1, "한글": "값"})
            data, _ = rx.recvfrom(65536)
            self.assertEqual(json.loads(data.decode("utf-8")), {"a": 1, "한글": "값"})
            s.close()
        finally:
            rx.close()


# ===========================================================================
# 5. VTube Studio packet builder/schema
# ===========================================================================
class TestVtsPackets(unittest.TestCase):
    def test_builders_and_schema(self):
        tok = build_authentication_token_request("PluginA", "Dev")
        self.assertEqual(tok["apiName"], "VTubeStudioPublicAPI")
        self.assertEqual(tok["apiVersion"], "1.0")
        self.assertEqual(tok["messageType"], "AuthenticationTokenRequest")
        self.assertEqual(tok["data"], {"pluginName": "PluginA", "pluginDeveloper": "Dev"})
        auth = build_authentication_request("PluginA", "Dev", "TOKEN123", "req1")
        self.assertEqual(auth["messageType"], "AuthenticationRequest")
        self.assertEqual(auth["data"]["authenticationToken"], "TOKEN123")
        self.assertEqual(auth["requestID"], "req1")
        lst = build_input_parameter_list_request()
        self.assertEqual(lst["messageType"], "InputParameterListRequest")

        pkt = build_inject_parameter_data_request({"FaceAngleX": 12.5, "EyeOpenLeft": 1.0}, face_found=True, request_id="i1")
        self.assertEqual(validate_inject_request(pkt), [])
        self.assertEqual(pkt["data"]["mode"], "set")
        self.assertEqual(pkt["data"]["parameterValues"][0], {"id": "FaceAngleX", "value": 12.5})
        json.dumps(pkt)  # 직렬화 가능
        # 리스트 입력 + weight
        pkt2 = build_inject_parameter_data_request([{"id": "MouthOpen", "value": 0.4, "weight": 0.5}], face_found=False, mode="add")
        self.assertEqual(validate_inject_request(pkt2), [])
        self.assertEqual(pkt2["data"]["mode"], "add")
        self.assertEqual(pkt2["data"]["parameterValues"][0]["weight"], 0.5)
        # 스키마 위반 검출
        bad = json.loads(json.dumps(pkt))
        bad["data"]["parameterValues"][0]["value"] = 2e6
        self.assertTrue(validate_inject_request(bad))
        bad2 = json.loads(json.dumps(pkt))
        bad2["apiName"] = "Other"
        self.assertTrue(validate_inject_request(bad2))
        bad3 = json.loads(json.dumps(pkt))
        bad3["data"]["parameterValues"] = []
        self.assertTrue(validate_inject_request(bad3))

    def test_normalized_mapping_with_bounds(self):
        norm = compute_vts_normalized(
            {"eyeBlinkLeft": 1.0, "jawOpen": 0.5, "eyeLookOutLeft": 0.5, "eyeLookInLeft": 0.1, "mouthSmileLeft": 0.6, "mouthSmileRight": 0.4},
            head_yaw=15.0, head_pitch=-5.0, head_roll=2.0,
        )
        self.assertEqual(norm["EyeOpenLeft"], (0.0, "unit"))
        self.assertAlmostEqual(norm["EyeLeftX"][0], 0.4)
        bounds = {"FaceAngleX": (-30.0, 30.0), "EyeOpenLeft": (0.0, 1.0), "EyeLeftX": (-1.0, 1.0), "MouthOpen": (0.0, 1.0), "MouthSmile": (0.0, 1.0)}
        values = map_normalized_to_bounds(norm, bounds)
        self.assertEqual(set(values.keys()), set(bounds.keys()))  # bounds 에 없는 파라미터는 제외
        self.assertAlmostEqual(values["FaceAngleX"], 15.0)
        self.assertAlmostEqual(values["EyeOpenLeft"], 0.0)
        self.assertAlmostEqual(values["EyeLeftX"], 0.4)
        self.assertAlmostEqual(values["MouthOpen"], 0.5)
        self.assertAlmostEqual(values["MouthSmile"], 0.5)
        bounds2 = parse_parameter_bounds(
            {"data": {"defaultParameters": [{"name": "FaceAngleX", "min": -30, "max": 30}], "customParameters": [{"name": "C1", "min": 0, "max": 1}]}}
        )
        self.assertEqual(bounds2, {"FaceAngleX": (-30.0, 30.0), "C1": (0.0, 1.0)})


# ===========================================================================
# 6. Config / preset / custom override
# ===========================================================================
class TestConfigAndPresets(unittest.TestCase):
    def test_preset_values(self):
        low, std, high = perf.PRESETS["low"], perf.PRESETS["standard"], perf.PRESETS["high"]
        self.assertEqual((low.key, low.label), ("low", "저사양"))
        self.assertEqual((low.width, low.height, low.fps, low.blendshape_tier), (320, 240, 15, 12))
        self.assertFalse(low.enable_preview)
        self.assertAlmostEqual(low.delta_threshold, 0.025)
        self.assertEqual((std.label, std.width, std.height, std.fps, std.blendshape_tier), ("일반", 480, 360, 30, 24))
        self.assertAlmostEqual(std.delta_threshold, 0.012)
        self.assertEqual((high.label, high.width, high.height, high.fps, high.blendshape_tier), ("고사양", 640, 480, 60, 68))
        self.assertAlmostEqual(high.delta_threshold, 0.005)
        self.assertEqual(perf.normalize_preset_key("potato"), "low")
        self.assertEqual(perf.normalize_preset_key("balanced"), "standard")
        self.assertEqual(perf.PRESET_ORDER, ("low", "standard", "high"))
        self.assertEqual(len(perf.TIER_SETS[12]), 12)
        self.assertEqual(len(perf.TIER_SETS[24]), 24)
        self.assertEqual(len(perf.TIER_SETS[52]), 52)

    def test_feature_toggle_filtering(self):
        all_on = {"enable_head_pose": True, "enable_eye_tracking": True, "enable_mouth_expression": True, "enable_micro_expressions": True, "enable_preview": True}
        names52 = perf.active_arkit_names(52, all_on)
        self.assertEqual(len(names52), 52)
        no_eye = dict(all_on, enable_eye_tracking=False)
        n = perf.active_arkit_names(52, no_eye)
        self.assertEqual(len(n), 52 - 19)
        self.assertNotIn("eyeBlinkLeft", n)
        self.assertNotIn("browDownLeft", n)
        self.assertIn("jawOpen", n)
        no_micro = perf.active_arkit_names(52, dict(all_on, enable_micro_expressions=False))
        self.assertEqual(len(no_micro), 52 - 19)
        self.assertNotIn("cheekPuff", no_micro)
        self.assertNotIn("noseSneerLeft", no_micro)
        no_mouth = perf.active_arkit_names(52, dict(all_on, enable_mouth_expression=False))
        self.assertEqual(len(no_mouth), 52 - 14)
        self.assertNotIn("jawOpen", no_mouth)
        self.assertNotIn("mouthSmileLeft", no_mouth)
        # tier ∩ feature
        self.assertEqual(len(perf.active_arkit_names(12, all_on)), 12)
        self.assertEqual(len(perf.active_arkit_names(12, no_eye)), 5)  # jawOpen + smile L/R + frown L/R
        # OpenXR feature filtering
        ox = perf.active_openxr_names(no_eye)
        self.assertNotIn("eyes_closed_l", ox)
        self.assertIn("jaw_drop", ox)
        self.assertEqual(set(perf.EYE_BLENDSHAPES) | set(perf.MOUTH_BLENDSHAPES) | set(perf.MICRO_BLENDSHAPES), set(ARKIT_52))

    def test_low_preset_free_override_custom_flag_persist(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "config.json"
            s = TrackerSettings()
            s.apply_preset("low")
            self.assertEqual(s.badge_text, "저사양")
            self.assertFalse(s.is_custom)
            # 저사양이어도 기능을 자유롭게 켜고 표정 수를 올린다 (강제 잠금 없음)
            s.enable_micro_expressions = True
            s.blendshape_tier = 52
            s.auto_quality_scale = True
            self.assertTrue(s.is_custom)
            self.assertEqual(s.badge_text, "저사양 · 사용자 조정")
            self.assertEqual(len(s.active_arkit()), 52)
            save_config(path, s)
            loaded, warns = load_config(path)
            self.assertEqual(warns, [])
            self.assertEqual(loaded.preset, "low")
            self.assertTrue(loaded.enable_micro_expressions)
            self.assertEqual(loaded.blendshape_tier, 52)
            self.assertTrue(loaded.auto_quality_scale)
            self.assertTrue(loaded.is_custom)
            self.assertEqual(loaded.badge_text, "저사양 · 사용자 조정")
            # 프리셋 기본값 복원 → 다시 비커스텀
            loaded.apply_preset(loaded.preset)
            self.assertFalse(loaded.is_custom)
            self.assertEqual(loaded.blendshape_tier, 12)

    def test_auto_quality_default_off_and_downgrade(self):
        s = TrackerSettings()
        self.assertFalse(s.auto_quality_scale)  # 기본 OFF
        ctl = perf.AutoQualityController(window=30, budget_ratio=0.85, floor_key="low", cooldown_s=2.0)
        fps = 30.0  # 예산 33.3ms, 85% = 28.3ms
        out = None
        for i in range(30):
            out = ctl.update(40.0, fps, "standard", now=i / 30.0)
        self.assertEqual(out, "low")  # 과부하 → 1단계 하향
        # low 는 하한 → 더 내려가지 않음
        ctl2 = perf.AutoQualityController(window=10)
        res = None
        for i in range(40):
            res = ctl2.update(999.0, 15.0, "low", now=i / 15.0)
        self.assertIsNone(res)
        self.assertEqual(ctl2.events, 0)
        # 여유 시 유지(자동 상향 없음)
        ctl3 = perf.AutoQualityController(window=10)
        for i in range(40):
            self.assertIsNone(ctl3.update(5.0, 30.0, "high", now=i / 30.0))
        # high → standard, 쿨다운 동안 추가 하향 없음
        ctl4 = perf.AutoQualityController(window=5, cooldown_s=5.0)
        first = None
        for i in range(5):
            first = ctl4.update(100.0, 60.0, "high", now=i / 60.0)
        self.assertEqual(first, "standard")
        nxt = None
        for i in range(10):
            nxt = ctl4.update(100.0, 60.0, "standard", now=1.0 + i / 60.0)
        self.assertIsNone(nxt)  # 쿨다운 중

    def test_broken_json_recovery(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "config.json"
            path.write_text('{"preset": "high", broken', encoding="utf-8")
            s, warns = load_config(path)
            self.assertTrue(warns)
            self.assertEqual(s.preset, "standard")
            backups = list(Path(td).glob("config.json.broken-*"))
            self.assertEqual(len(backups), 1)
            self.assertIn("broken", backups[0].read_text(encoding="utf-8"))
            # 정상 저장/복원
            s.apply_preset("high")
            save_config(path, s)
            s2, w2 = load_config(path)
            self.assertEqual(w2, [])
            self.assertEqual(s2.preset, "high")
            self.assertEqual(s2.width, 640)

    def test_settings_sanitize(self):
        s, warns = TrackerSettings.from_dict({"fps": 999, "width": -5, "blendshape_tier": 37, "engine": "nope", "vmc_port": "abc", "output_hz": 7})
        self.assertEqual(s.fps, 60)
        self.assertEqual(s.blendshape_tier, 52)
        self.assertEqual(s.engine, "mediapipe")
        self.assertEqual(s.vmc_port, 39539)
        self.assertEqual(s.output_hz, 15.0)
        self.assertTrue(warns)


# ===========================================================================
# 7. FrameInterpolator (끊김 자동 보간)
# ===========================================================================
class TestFrameInterpolator(unittest.TestCase):
    def test_15fps_to_60fps_jump_reduction(self):
        interp = FrameInterpolator(enabled=True)
        keys = ["jawOpen", "mouthSmileLeft"]
        interp.set_keys(keys)
        dt_in = 1.0 / 15.0
        dt_out = 1.0 / 60.0
        samples = []  # (t, value)
        duration = 1.2
        n_in = int(duration / dt_in) + 1
        for k in range(n_in):
            t = k * dt_in
            v = min(1.0, t / 0.8)
            samples.append((t, v))
        raw_max = max(abs(samples[i + 1][1] - samples[i][1]) for i in range(len(samples) - 1))
        outputs = []
        si = 0
        t = 0.0
        while t <= duration + 1e-9:
            while si < len(samples) and samples[si][0] <= t + 1e-9:
                st, v = samples[si]
                interp.push_sample(st, {"jawOpen": v, "mouthSmileLeft": v * 0.5}, 0.0, 0.0, 0.0)
                si += 1
            out = interp.sample(t)
            outputs.append(out.blendshapes["jawOpen"])
            t += dt_out
        deltas = [abs(outputs[i] - outputs[i - 1]) for i in range(1, len(outputs))]
        self.assertLess(max(deltas), raw_max * 0.5)  # 프레임 간 최대 변화량 대폭 완화
        self.assertGreater(max(deltas), 0.0)
        self.assertGreater(outputs[-1], 0.8)  # 따라잡음 확인

    def test_step_jump_softened_and_clamped(self):
        interp = FrameInterpolator(enabled=True)
        interp.set_keys(["jawOpen"])
        outputs = []
        for frame in range(30):  # 15fps x 30 = 2초
            tf = frame / 15.0
            v = 0.0 if tf < 0.5 else 1.0
            interp.push_sample(tf, {"jawOpen": v}, 0.0, 0.0, 0.0)
            for k in range(4):
                tk = tf + k / 60.0
                outputs.append(interp.sample(tk).blendshapes["jawOpen"])
        deltas = [abs(outputs[i] - outputs[i - 1]) for i in range(1, len(outputs))]
        self.assertLess(max(deltas), 0.6)  # 원시 계단(1.0) 대비 완화
        self.assertTrue(all(0.0 <= v <= 1.0 for v in outputs))  # 오버슈트 없음
        self.assertGreater(outputs[-1], 0.95)

    def test_neutral_return_after_500ms(self):
        interp = FrameInterpolator(enabled=True, neutral_after_ms=500.0, neutral_blend_ms=350.0)
        interp.set_keys(["mouthSmileLeft"])
        interp.push_sample(0.0, {"mouthSmileLeft": 1.0}, 30.0, -10.0, 5.0)
        vals = {}
        for i in range(1, 200):  # 3.3초
            t = i / 60.0
            out = interp.sample(t)
            vals[round(t, 3)] = (out.blendshapes["mouthSmileLeft"], out.head_yaw, out.face_found)
        self.assertGreater(vals[0.5][0], 0.9)       # 500ms 전까지는 유지
        self.assertTrue(vals[0.5][2])
        mid = vals[1.1][0]
        self.assertGreater(mid, 0.0)
        self.assertLess(mid, 0.5)                   # 부드럽게 감쇠 중
        self.assertFalse(vals[1.1][2])
        self.assertLess(vals[3.2][0], 0.01)         # 중립(표정 0)으로 복귀
        self.assertLess(abs(vals[3.2][1]), 0.1)     # 정면 복귀
        # 단조 감소 확인
        seq = [vals[k][0] for k in sorted(vals) if k >= 0.5]
        self.assertTrue(all(seq[i] <= seq[i - 1] + 1e-9 for i in range(1, len(seq))))

    def test_nan_and_overshoot_guard(self):
        interp = FrameInterpolator(enabled=True, max_extrapolate_ms=120.0, max_blend_velocity=4.0)
        interp.set_keys(["a"])
        interp.push_sample(0.0, {"a": 0.0}, 0.0, 0.0, 0.0)
        interp.push_sample(0.1, {"a": float("nan")}, float("nan"), 999.0, -999.0)
        out = interp.sample(0.3)
        self.assertTrue(0.0 <= out.blendshapes["a"] <= 1.0)
        self.assertTrue(math.isfinite(out.head_yaw))
        self.assertLessEqual(abs(out.head_pitch), 60.0)
        self.assertLessEqual(abs(out.head_roll), 60.0)
        interp.push_sample(0.4, {"a": 5.0}, 200.0, -200.0, 100.0)
        for k in range(1, 30):
            o = interp.sample(0.4 + k / 60.0)
            self.assertTrue(0.0 <= o.blendshapes["a"] <= 1.0)
            self.assertLessEqual(abs(o.head_yaw), 60.0)
        # 비정상 시간
        o2 = interp.sample(float("nan"))
        self.assertTrue(math.isfinite(o2.head_yaw))

    def test_disabled_holds_then_snaps_neutral(self):
        interp = FrameInterpolator(enabled=False, neutral_after_ms=500.0)
        interp.set_keys(["a"])
        interp.push_sample(0.0, {"a": 0.7}, 10.0, 0.0, 0.0)
        self.assertAlmostEqual(interp.sample(0.2).blendshapes["a"], 0.7)
        out = interp.sample(0.6)
        self.assertEqual(out.blendshapes["a"], 0.0)
        self.assertFalse(out.face_found)


# ===========================================================================
# 8. EmotionEngine (9 감정 + 히스테리시스)
# ===========================================================================
class TestEmotionEngine(unittest.TestCase):
    SYNTH = {
        "happy": {"mouthSmileLeft": 0.9, "mouthSmileRight": 0.9, "cheekSquintLeft": 0.6, "cheekSquintRight": 0.6},
        "sad": {"mouthFrownLeft": 0.8, "mouthFrownRight": 0.8, "browInnerUp": 0.6, "mouthShrugLower": 0.5},
        "angry": {"browDownLeft": 0.9, "browDownRight": 0.9, "noseSneerLeft": 0.6, "noseSneerRight": 0.6,
                  "mouthStretchLeft": 0.5, "mouthStretchRight": 0.5, "eyeSquintLeft": 0.3, "eyeSquintRight": 0.3},
        "surprised": {"eyeWideLeft": 0.9, "eyeWideRight": 0.9, "browInnerUp": 0.8, "browOuterUpLeft": 0.8,
                      "browOuterUpRight": 0.8, "jawOpen": 0.7},
        "shy": {"mouthPucker": 0.8, "eyeSquintLeft": 0.6, "eyeSquintRight": 0.6, "mouthSmileLeft": 0.5,
                "mouthSmileRight": 0.5, "cheekSquintLeft": 0.5, "cheekSquintRight": 0.5, "mouthFunnel": 0.4},
        "sleepy": {"eyeSquintLeft": 0.9, "eyeSquintRight": 0.9, "eyeBlinkLeft": 0.4, "eyeBlinkRight": 0.4, "mouthShrugLower": 0.3},
        "wink_left": {"eyeBlinkLeft": 0.95, "eyeBlinkRight": 0.02, "mouthSmileLeft": 0.5, "mouthSmileRight": 0.5},
        "wink_right": {"eyeBlinkRight": 0.95, "eyeBlinkLeft": 0.02, "mouthSmileLeft": 0.5, "mouthSmileRight": 0.5},
    }

    def test_scores_for_each_emotion(self):
        self.assertEqual(len(EMOTIONS), 9)
        neutral_scores = EmotionEngine.compute_scores({})
        self.assertEqual(max(neutral_scores, key=neutral_scores.get), "neutral")
        for name, blends in self.SYNTH.items():
            scores = EmotionEngine.compute_scores(blends)
            top = max(scores, key=scores.get)
            self.assertEqual(top, name, msg=f"{name} 오분류 → {top} {scores}")
            self.assertGreaterEqual(scores[name], 0.5)
        # 점수는 모두 0~1
        for name, blends in self.SYNTH.items():
            for k, v in EmotionEngine.compute_scores(blends).items():
                self.assertTrue(0.0 <= v <= 1.0)

    def _drive(self, engine, blends, t0, n, dt=1 / 60.0):
        res = None
        for i in range(n):
            res = engine.update(blends, t0 + i * dt)
        return res

    def test_sustained_detection_all_emotions(self):
        for name, blends in self.SYNTH.items():
            eng = EmotionEngine(min_hold_ms=140.0)
            res = self._drive(eng, blends, 0.0, 20)  # ~333ms
            self.assertEqual(res.emotion, name, msg=f"{name} 미검출")
            self.assertEqual(res.emotion_id, EMOTIONS.index(name))
            self.assertTrue(0.0 < res.score <= 1.0)
            # 중립 복귀
            res2 = self._drive(eng, {}, 1.0, 5)
            self.assertEqual(res2.emotion, "neutral")

    def test_blink_does_not_trigger_wink_or_sleepy(self):
        eng = EmotionEngine(min_hold_ms=140.0)
        self._drive(eng, {}, 0.0, 5)
        # 왼쪽 눈만 80ms 깜빡임
        r = None
        for i in range(5):
            r = eng.update({"eyeBlinkLeft": 0.95, "eyeBlinkRight": 0.05}, 0.1 + i / 60.0)
            self.assertEqual(r.emotion, "neutral")
        # 양쪽 눈 깜빡임 66ms
        for i in range(4):
            r = eng.update({"eyeBlinkLeft": 0.95, "eyeBlinkRight": 0.95}, 0.3 + i / 60.0)
            self.assertEqual(r.emotion, "neutral")
        r = self._drive(eng, {}, 0.5, 10)
        self.assertEqual(r.emotion, "neutral")

    def test_hysteresis_changed_flag(self):
        eng = EmotionEngine(min_hold_ms=100.0, threshold=0.45, hysteresis=0.08)
        r0 = eng.update({}, 0.0)
        self.assertFalse(r0.changed)
        res = None
        changed_count = 0
        for i in range(1, 60):
            res = eng.update(self.SYNTH["happy"], i / 60.0)
            changed_count += 1 if res.changed else 0
        self.assertEqual(res.emotion, "happy")
        self.assertEqual(changed_count, 1)
        # 문턱 바로 위(진입에는 부족한 0.50) 점수면 전환하지 않는다: 약한 표정
        eng2 = EmotionEngine(min_hold_ms=50.0)
        weak = {"mouthSmileLeft": 0.55, "mouthSmileRight": 0.55}  # happy 점수 0.44 < 0.53
        r = self._drive(eng2, weak, 0.0, 30)
        self.assertEqual(r.emotion, "neutral")

    def test_output_mappings(self):
        self.assertEqual(EMOTION_TO_VMC["happy"], ("Joy",))
        self.assertEqual(EMOTION_TO_VMC["sad"], ("Sorrow",))
        self.assertEqual(EMOTION_TO_VMC["angry"], ("Angry",))
        self.assertEqual(EMOTION_TO_VMC["surprised"], ("Surprised",))
        vals = EmotionEngine.vmc_emotion_values("happy", 0.9)
        self.assertEqual(set(vals.keys()), set(VMC_EMOTION_BLEND_NAMES))
        self.assertAlmostEqual(vals["Joy"], 0.9)
        self.assertEqual(vals["Angry"], 0.0)
        self.assertEqual(EmotionEngine.vrchat_emotion_id("shy"), 5)
        self.assertEqual(EmotionEngine.vrchat_emotion_id("wink_right"), 8)
        self.assertEqual(EmotionEngine.vrchat_emotion_id("unknown"), 0)
        # sprite keys
        self.assertEqual(EmotionEngine.sprite_key_for("neutral", talking=False, both_closed=False), "idle_open")
        self.assertEqual(EmotionEngine.sprite_key_for("neutral", talking=True, both_closed=False), "talk_open")
        self.assertEqual(EmotionEngine.sprite_key_for("neutral", talking=False, both_closed=True), "blink_closed")
        self.assertEqual(EmotionEngine.sprite_key_for("neutral", talking=True, both_closed=True), "blink_talk")
        self.assertEqual(EmotionEngine.sprite_key_for("shy"), "shy")
        # 얼굴 미감지 → neutral
        eng = EmotionEngine()
        r = eng.update(self.SYNTH["happy"], 0.0, face_found=False)
        self.assertEqual(r.emotion, "neutral")
        self.assertEqual(r.sprite_key, "idle_open")


# ===========================================================================
# 9. Avatar Studio
# ===========================================================================
def make_glb(doc: dict) -> bytes:
    j = json.dumps(doc).encode("utf-8")
    j += b" " * ((4 - len(j) % 4) % 4)
    total = 12 + 8 + len(j)
    return struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<II", len(j), 0x4E4F534A) + j


class TestAvatarStudio(unittest.TestCase):
    def test_catalog_and_custom_app(self):
        apps = list_avatar_apps()
        ids = [a["id"] for a in apps]
        for expected in ("vroid_studio", "veadotube_mini", "vseeface", "live2d_cubism", "custom"):
            self.assertIn(expected, ids)
        self.assertTrue(get_avatar_app("vroid_studio")["recommended"])
        self.assertTrue(get_avatar_app("veadotube_mini")["recommended"])
        self.assertIsNone(get_avatar_app("nope"))
        self.assertEqual(len(app_choices()), 5)
        # custom .exe path validation + save/restore via settings
        with tempfile.TemporaryDirectory() as td:
            fake = Path(td) / "MyAvatarMaker.exe"
            fake.write_bytes(b"MZ")
            ok, msg = validate_custom_app_path(str(fake))
            self.assertTrue(ok, msg)
            ok2, _ = validate_custom_app_path(str(Path(td) / "missing.exe"))
            self.assertFalse(ok2)
            ok3, _ = validate_custom_app_path(td)
            self.assertFalse(ok3)
            cfg = AvatarStudioConfig(chosen_app="custom", custom_app_path=str(fake), character_description="파란 머리 고양이 후드 2D 캐릭터")
            cfg.normalize()
            s = TrackerSettings()
            s.avatar_studio = cfg.to_dict()
            with tempfile.TemporaryDirectory() as td2:
                p = Path(td2) / "config.json"
                save_config(p, s)
                s2, _ = load_config(p)
                cfg2 = AvatarStudioConfig.from_dict(s2.avatar_studio)
                self.assertEqual(cfg2.chosen_app, "custom")
                self.assertEqual(cfg2.custom_app_path, str(fake))
                self.assertEqual(cfg2.ai_mode, "prompt_only")  # 기본 OFF
                self.assertEqual(cfg2.image_scope, "basic4")

    def test_prompt_sets_4_and_12(self):
        p4 = generate_prompt_set("파란 머리 고양이 후드 2D 캐릭터", "basic4")
        self.assertEqual([p["id"] for p in p4], list(BASIC_4_IDS))
        p12 = generate_prompt_set("파란 머리 고양이 후드 2D 캐릭터", "all12")
        self.assertEqual(len(p12), 12)
        self.assertEqual([p["id"] for p in p12], list(ALL_12_IDS))
        for item in p12:
            self.assertIn("파란 머리 고양이 후드 2D 캐릭터", item["prompt"])
            self.assertTrue(item["negative_prompt"])
            self.assertTrue(item["file"].endswith(".png"))
        self.assertEqual(EMOTION_8_IDS, ("happy", "sad", "angry", "surprised", "shy", "sleepy", "wink_left", "wink_right"))

    def test_parse_mock_image_responses(self):
        png = make_solid_png(8, 8, (255, 0, 0))
        b64 = base64.b64encode(png).decode("ascii")
        sd = parse_image_response({"images": [b64], "info": "{}"}, "local_sd")
        self.assertEqual(sd[0], png)
        sd2 = parse_image_response({"images": ["data:image/png;base64," + b64]}, "local_sd")
        self.assertEqual(sd2[0], png)
        oa = parse_image_response({"data": [{"b64_json": b64}]}, "openai_compatible")
        self.assertEqual(oa[0], png)
        oa_url = parse_image_response({"data": [{"url": "http://x/img.png"}]}, "openai_compatible", http_get=lambda u: png)
        self.assertEqual(oa_url[0], png)
        with self.assertRaises(ImageGenError):
            parse_image_response({"images": []}, "local_sd")
        with self.assertRaises(ImageGenError):
            parse_image_response({"data": []}, "openai_compatible")
        with self.assertRaises(ValueError):
            parse_image_response({"images": [b64]}, "unknown")
        json.dumps(png[:0].decode(errors="ignore"))

    def test_generate_images_mock_and_fallback(self):
        png = make_solid_png(8, 8, (0, 128, 255))
        b64 = base64.b64encode(png).decode("ascii")
        calls = []

        def fake_post(url, headers, body, timeout=120.0):
            calls.append((url, headers, body))
            if "fail" in body["prompt"]:
                raise ImageGenError("연결 실패(모의)")
            if "sdapi" in url:
                return {"images": [b64]}
            return {"data": [{"b64_json": b64}]}

        with tempfile.TemporaryDirectory() as td:
            # prompt_only(기본): 네트워크 호출 없음
            cfg0 = AvatarStudioConfig(character_description="테스트 캐릭터", ai_mode="prompt_only")
            rep0 = generate_images(generate_prompt_set("테스트 캐릭터", "basic4"), cfg0, td, http_post=fake_post)
            self.assertEqual(rep0["mode"], "prompt_only")
            self.assertEqual(calls, [])
            self.assertTrue(Path(rep0["prompt_files"][0]).is_file())
            # local_sd: 4장 생성
            d1 = Path(td) / "sd"
            cfg1 = AvatarStudioConfig(character_description="테스트 캐릭터", ai_mode="local_sd", local_sd_url="http://127.0.0.1:7860")
            rep1 = generate_images(generate_prompt_set("테스트 캐릭터", "basic4"), cfg1, d1, http_post=fake_post)
            self.assertEqual(rep1["ok"], list(BASIC_4_IDS))
            self.assertEqual(rep1["failed"], [])
            for eid in BASIC_4_IDS:
                self.assertTrue((d1 / f"{eid}.png").is_file())
            self.assertTrue(any("sdapi/v1/txt2img" in c[0] for c in calls))
            # openai_compatible: 12장 + Authorization 헤더
            d2 = Path(td) / "oa"
            calls.clear()
            cfg2 = AvatarStudioConfig(character_description="테스트 캐릭터", ai_mode="openai_compatible", openai_api_key="sk-" + "test-key-1234567890", openai_base_url="https://api.example.com/v1", image_scope="all12")
            rep2 = generate_images(generate_prompt_set("테스트 캐릭터", "all12"), cfg2, d2, http_post=fake_post)
            self.assertEqual(len(rep2["ok"]), 12)
            self.assertEqual(calls[0][0], "https://api.example.com/v1/images/generations")
            self.assertIn("Bearer sk-" + "test-key-1234567890", calls[0][1]["Authorization"])
            # 실패 → 프롬프트 폴백
            d3 = Path(td) / "fail"
            cfg3 = AvatarStudioConfig(character_description="fail 캐릭터", ai_mode="local_sd")
            rep3 = generate_images(generate_prompt_set("fail 캐릭터", "basic4"), cfg3, d3, http_post=fake_post)
            self.assertEqual(rep3["ok"], [])
            self.assertEqual(len(rep3["failed"]), 4)
            self.assertEqual(rep3["fallback"], "prompt_only")
            self.assertTrue((d3 / "prompts.txt").is_file())
            self.assertTrue(rep3["error"])

    def test_vrm_inspection_vrm0_vrm1_and_damaged(self):
        vrm0 = {
            "asset": {"version": "2.0"},
            "extensions": {
                "VRM": {
                    "exporterVersion": "VRoidStudio-1.0",
                    "blendShapeMaster": {
                        "blendShapeGroups": [
                            {"presetName": "joy", "name": "Joy"},
                            {"presetName": "blink_l", "name": "Blink_L"},
                            {"presetName": "a", "name": "A"},
                            {"presetName": "unknown", "name": "Surprised"},
                        ]
                    },
                }
            },
            "meshes": [{"extras": {"targetNames": ["eyeBlinkLeft", "eyeBlinkRight", "jawOpen", "mouthSmileLeft", "browDownLeft"]}}],
        }
        with tempfile.TemporaryDirectory() as td:
            p0 = Path(td) / "a.vrm"
            p0.write_bytes(make_glb(vrm0))
            r = inspect_vrm_file(p0)
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["format"], "VRM 0.x")
            self.assertEqual(r["version"], "VRoidStudio-1.0")
            self.assertIn("joy", r["preset_expressions"])
            self.assertIn("Surprised", r["custom_expressions"])
            self.assertEqual(len(r["arkit52_present"]), 5)
            self.assertEqual(len(r["arkit52_missing"]), 47)
            self.assertEqual(len(r["core12_present"]), 5)
            self.assertIn("mouthSmileRight", r["core12_missing"])
            ext = r["extended_emotions"]
            self.assertTrue(ext["joy/happy"]["found"])
            self.assertTrue(ext["surprised"]["found"])
            self.assertFalse(ext["sorrow/sad"]["found"])
            self.assertIn("sorrow/sad", r["extended_emotions_missing"])
            self.assertIn("VRM 0.x", vrm_report_summary(r))

            vrm1 = {
                "asset": {"version": "2.0"},
                "extensions": {
                    "VRMC_vrm": {
                        "specVersion": "1.0",
                        "expressions": {
                            "preset": {k: {"morphTargetBinds": []} for k in ("happy", "sad", "angry", "relaxed", "surprised", "blink", "aa")},
                            "custom": {"lookUp": {"morphTargetBinds": []}},
                        },
                    }
                },
                "meshes": [{"extras": {"targetNames": [n for n in ARKIT_52]}}],
            }
            p1 = Path(td) / "b.vrm"
            p1.write_bytes(make_glb(vrm1))
            r1 = inspect_vrm_file(p1)
            self.assertTrue(r1["ok"])
            self.assertEqual(r1["format"], "VRM 1.0")
            self.assertEqual(r1["arkit52_missing"], [])
            self.assertEqual(r1["arkit52_coverage"], 100.0)
            self.assertEqual(r1["core12_missing"], [])
            self.assertEqual(r1["extended_emotions_missing"], [])

            # 손상/비VRM 안전 거부
            bad1 = Path(td) / "bad1.vrm"
            bad1.write_bytes(b"this is not a glb file at all........")
            rb = inspect_vrm_file(bad1)
            self.assertFalse(rb["ok"])
            self.assertTrue(rb["error"])
            bad2 = Path(td) / "bad2.vrm"
            good = make_glb(vrm0)
            bad2.write_bytes(good[:20])  # truncated
            self.assertFalse(inspect_vrm_file(bad2)["ok"])
            bad3 = Path(td) / "bad3.vrm"
            bad3.write_bytes(struct.pack("<4sII", b"glTF", 2, 30) + struct.pack("<II", 6, 0x4E4F534A) + b"{bad}}")
            self.assertFalse(inspect_vrm_file(bad3)["ok"])
            plain = Path(td) / "plain.glb"
            plain.write_bytes(make_glb({"asset": {"version": "2.0"}}))
            rp = inspect_vrm_file(plain)
            self.assertFalse(rp["ok"])
            self.assertIn("VRM 확장 없음", rp["format"])
            self.assertFalse(inspect_vrm_file(Path(td) / "missing.vrm")["ok"])

    def test_package_pngtuber_pack(self):
        imgs = {eid: make_solid_png(16, 16) for eid in BASIC_4_IDS}
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "pack"
            rep = package_pngtuber_pack(imgs, out, name="테스트", description="설명")
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["sprite_count"], 4)
            manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["name"], "테스트")
            self.assertEqual(len(manifest["sprites"]), 4)
            self.assertEqual(manifest["emotion_sprites"]["neutral"], {"open": "idle_open", "blink": "blink_closed", "talk": "talk_open", "blink_talk": "blink_talk"})
            self.assertNotIn("happy", manifest["emotion_sprites"])
            for eid in BASIC_4_IDS:
                self.assertTrue((out / f"{eid}.png").is_file())
            self.assertEqual(rep["warnings"], ["세부 감정 8종 중 아직 없는 스프라이트: " + ", ".join(EMOTION_8_IDS)])
            # 12종 전체
            imgs12 = {eid: make_solid_png(16, 16) for eid in ALL_12_IDS}
            rep12 = package_pngtuber_pack(imgs12, Path(td) / "pack12")
            self.assertEqual(rep12["sprite_count"], 12)
            self.assertIn("happy", rep12["manifest"]["emotion_sprites"])
            self.assertEqual(rep12["manifest"]["emotion_sprites"]["happy"], {"open": "happy", "blink": "happy"})
            self.assertEqual(rep12["warnings"], [])
            # 기본 4종 누락 → 거부
            with self.assertRaises(ValueError):
                package_pngtuber_pack({"idle_open": make_solid_png()}, Path(td) / "pack_bad")
            # PNG 아님 → 거부
            bad = dict(imgs)
            bad["idle_open"] = b"not png"
            with self.assertRaises(ValueError):
                package_pngtuber_pack(bad, Path(td) / "pack_bad2")


# ===========================================================================
# 10. Built-in PNGTuber stage (pure logic, headless)
# ===========================================================================
class TestPngtuberStage(unittest.TestCase):
    def test_background_codes(self):
        self.assertEqual(background_color("chroma_green"), "#00FF00")
        self.assertEqual(background_color("chroma_blue"), "#0000FF")
        self.assertEqual(background_color("dark"), "#111827")
        self.assertEqual(background_color("unknown"), "#00FF00")
        self.assertEqual(set(STAGE_BACKGROUNDS.keys()), {"chroma_green", "chroma_blue", "dark"})
        self.assertIn("#00FF00", background_label("chroma_green"))

    def test_sprite_key_resolution(self):
        self.assertEqual(resolve_sprite_key(None), "idle_open")
        self.assertEqual(resolve_sprite_key({"found": False, "sprite_key": "happy"}), "idle_open")
        self.assertEqual(resolve_sprite_key({"found": True, "sprite_key": "sad"}), "sad")
        # sprite_key 없으면 감정+블렌드로 계산
        self.assertEqual(resolve_sprite_key({"found": True, "emotion": "happy", "blendshapes": {}}), "happy")
        self.assertEqual(resolve_sprite_key({"found": True, "emotion": "neutral", "blendshapes": {"jawOpen": 0.6}}), "talk_open")
        self.assertEqual(resolve_sprite_key({"found": True, "emotion": "neutral", "blendshapes": {"eyeBlinkLeft": 0.9, "eyeBlinkRight": 0.9}}), "blink_closed")
        self.assertEqual(resolve_sprite_key({"found": True, "emotion": "neutral", "blendshapes": {"jawOpen": 0.6, "eyeBlinkLeft": 0.9, "eyeBlinkRight": 0.9}}), "blink_talk")
        self.assertEqual(resolve_sprite_key({"found": True, "emotion": "wink_right", "blendshapes": {}}), "wink_right")

    def test_bounce_and_vector_and_library(self):
        self.assertEqual(compute_bounce_offset(0.1, "neutral", talking=False, enabled=True), 0.0)
        self.assertEqual(compute_bounce_offset(0.1, "neutral", talking=True, enabled=False), 0.0)
        self.assertGreater(compute_bounce_offset(0.0833, "neutral", talking=True), 1.0)
        self.assertGreater(compute_bounce_offset(0.1, "happy", talking=False), 0.0)
        self.assertEqual(compute_bounce_offset(float("nan"), "happy", talking=True), 0.0)
        for key in ("idle_open", "blink_closed", "wink_left", "wink_right", "sleepy", "sad", "happy"):
            shp = vector_character_shapes(key)
            self.assertEqual(shp["key"], key)
            self.assertTrue(shp["mouth"])
        self.assertEqual(vector_character_shapes("blink_closed")["left_eye"], "closed")
        self.assertEqual(vector_character_shapes("wink_left")["right_eye"], "open")
        self.assertEqual(vector_character_shapes("wink_left")["left_eye"], "closed")
        self.assertEqual(vector_character_shapes("sleepy")["left_eye"], "half")
        with tempfile.TemporaryDirectory() as td:
            lib = SpriteLibrary(td)
            self.assertFalse(lib.has_images)
            self.assertEqual(len(lib.missing()), 12)
            (Path(td) / "idle_open.png").write_bytes(make_solid_png())
            (Path(td) / "happy.png").write_bytes(make_solid_png())
            lib.scan()
            self.assertTrue(lib.has_images)
            self.assertEqual(set(lib.files.keys()), {"idle_open", "happy"})
            self.assertEqual(len(lib.missing()), 10)


# ===========================================================================
# 11. Local WebSocket bridge (RFC 6455)
# ===========================================================================
def recv_server_frame(sock: socket.socket) -> tuple:
    hdr = b""
    while len(hdr) < 2:
        chunk = sock.recv(2 - len(hdr))
        if not chunk:
            raise ConnectionError("closed")
        hdr += chunk
    b0, b1 = hdr[0], hdr[1]
    opcode = b0 & 0x0F
    length = b1 & 0x7F
    if length == 126:
        length = struct.unpack(">H", _recv_exact(sock, 2))[0]
    elif length == 127:
        length = struct.unpack(">Q", _recv_exact(sock, 8))[0]
    payload = _recv_exact(sock, length)
    return opcode, payload


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("closed")
        buf += chunk
    return buf


def find_free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class TestLocalWsBridge(unittest.TestCase):
    def test_rfc6455_primitives(self):
        # RFC 6455 §1.3 예제 키
        self.assertEqual(compute_accept_key("dGhlIHNhbXBsZSBub25jZQ=="), "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=")
        resp = build_handshake_response("dGhlIHNhbXBsZSBub25jZQ==")
        self.assertIn(b"101 Switching Protocols", resp)
        self.assertIn(b"Sec-WebSocket-Accept: s3pPLMBiTxaQ9kYGzzhZRbK+xOo=", resp)
        # frame lengths
        f1 = encode_frame(b"hi")
        self.assertEqual(f1, b"\x81\x02hi")
        f2 = encode_text_frame("가" * 100)  # 300 bytes → 126 + 2바이트 길이
        self.assertEqual(f2[0], 0x81)
        self.assertEqual(f2[1], 126)
        self.assertEqual(struct.unpack(">H", f2[2:4])[0], 300)
        f3 = encode_frame(b"x" * 70000)
        self.assertEqual(f3[1], 127)
        self.assertEqual(struct.unpack(">Q", f3[2:10])[0], 70000)
        # masked client frame decode
        payload = b"hello"
        mask = b"\x01\x02\x03\x04"
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        frame = bytes([0x81, 0x80 | len(payload)]) + mask + masked
        self.assertEqual(decode_client_frame(frame), (0x1, b"hello", len(frame)))
        self.assertIsNone(decode_client_frame(frame[:3]))
        self.assertIsNone(decode_client_frame(b"\x81"))

    def test_bridge_payload_schema(self):
        hello = make_hello_payload("1.0.0", "high", "openxr")
        self.assertEqual(validate_bridge_payload(hello), [])
        good = {
            "type": "frame", "t": 0.1, "found": True, "emotion": "happy", "emotion_id": 1, "emotion_score": 0.8,
            "sprite_key": "happy", "head": {"yaw": 1.0, "pitch": 0.0, "roll": 0.0, "quat": [0, 0, 0, 1]},
            "blendshapes": {"jawOpen": 0.5}, "openxr": None,
        }
        self.assertEqual(validate_bridge_payload(good), [])
        bad = dict(good, head={"yaw": 1.0, "pitch": 0.0, "roll": 0.0, "quat": [0, 0, 1]})
        self.assertTrue(validate_bridge_payload(bad))
        bad2 = dict(good, found="yes")
        self.assertTrue(validate_bridge_payload(bad2))
        bad3 = dict(good, emotion_id=True)
        self.assertTrue(validate_bridge_payload(bad3))

    def test_server_loopback(self):
        port = find_free_port()
        server = BridgeServer(host="127.0.0.1", port=port, hello_factory=lambda: make_hello_payload("1.0.0", "high"), max_fps=240.0)
        self.assertTrue(server.start(), server.last_error)
        try:
            sock = socket.create_connection(("127.0.0.1", port), timeout=3.0)
            key = "dGhlIHNhbXBsZSBub25jZQ=="
            req = (
                "GET / HTTP/1.1\r\nHost: 127.0.0.1\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
            ).encode()
            sock.sendall(req)
            buf = bytearray()

            def recv_frame_buffered():
                while True:
                    if len(buf) >= 2:
                        length = buf[1] & 0x7F
                        off = 2
                        if length == 126 and len(buf) >= 4:
                            length = struct.unpack(">H", buf[2:4])[0]
                            off = 4
                        elif length == 127 and len(buf) >= 10:
                            length = struct.unpack(">Q", buf[2:10])[0]
                            off = 10
                        if length < 126 or off > 2:
                            if len(buf) >= off + length:
                                opcode = buf[0] & 0x0F
                                payload = bytes(buf[off : off + length])
                                del buf[: off + length]
                                return opcode, payload
                    chunk = sock.recv(4096)
                    if not chunk:
                        raise ConnectionError("closed")
                    buf.extend(chunk)

            while b"\r\n\r\n" not in bytes(buf):
                buf.extend(sock.recv(1024))
            head = bytes(buf).split(b"\r\n\r\n", 1)[0]
            del buf[: len(head) + 4]
            self.assertIn(b"101 Switching Protocols", head)
            self.assertIn(b"s3pPLMBiTxaQ9kYGzzhZRbK+xOo=", head)
            op, payload = recv_frame_buffered()
            self.assertEqual(op, 0x1)
            hello = json.loads(payload.decode("utf-8"))
            self.assertEqual(hello["type"], "hello")
            self.assertEqual(validate_bridge_payload(hello), [])
            frame = {
                "type": "frame", "t": 0.5, "found": True, "emotion": "happy", "emotion_id": 1, "emotion_score": 0.9,
                "sprite_key": "happy", "head": {"yaw": 12.0, "pitch": 3.0, "roll": -2.0, "quat": [0.0, 0.1, 0.0, 0.99]},
                "blendshapes": {"jawOpen": 0.4, "eyeBlinkLeft": 0.05}, "openxr": None,
            }
            self.assertEqual(validate_bridge_payload(frame), [])
            server.publish(frame)
            op2, payload2 = recv_frame_buffered()
            self.assertEqual(op2, 0x1)
            self.assertEqual(json.loads(payload2.decode("utf-8")), frame)
            time.sleep(0.05)  # 서버 스레드 카운터 갱신 대기
            self.assertEqual(server.frames_sent, 1)
            self.assertEqual(server.clients_served, 1)
            # close frame from client (masked)
            sock.sendall(bytes([0x88, 0x80, 0, 0, 0, 0]))
            op3, _ = recv_frame_buffered()
            self.assertEqual(op3, 0x8)
            sock.close()
        finally:
            server.stop()

    def test_pipeline_bridge_payload_schema(self):
        s = TrackerSettings()
        s.apply_preset("high")
        s.engine = "mock"
        s.ws_bridge_enabled = False
        engine = MockEngine()
        pipe = TrackerPipeline(s, engine, senders_enabled=False)
        pipe.process_frame(None, 0, now=0.0)
        tick = pipe.output_tick(now=0.05)
        payload = pipe.bridge_payload(tick)
        self.assertEqual(validate_bridge_payload(payload), [])
        self.assertIsNotNone(payload["openxr"])
        self.assertEqual(len(payload["openxr"]), 68)
        self.assertIn("emotion", payload)
        pipe.close()


# ===========================================================================
# 12. Pipeline end-to-end (mock engine): emotion, calibration, tier 68, VMC
# ===========================================================================
class TestPipeline(unittest.TestCase):
    def test_mock_pipeline_60_frames_and_openxr68(self):
        s = TrackerSettings()
        s.apply_preset("high")
        s.engine = "mock"
        s.ws_bridge_enabled = False
        pipe = TrackerPipeline(s, MockEngine(), senders_enabled=True)
        pipe.reset_stats()
        frames_sink = []
        pipe.frame_sink = frames_sink.append
        for i in range(60):
            tf = i / 60.0
            pf = pipe.process_frame(None, int(tf * 1000), now=tf)
            self.assertTrue(pf.found)
            t = pipe.output_tick(now=tf + 0.008)
            self.assertIsNotNone(t.openxr)
            self.assertEqual(len(t.openxr), 68)
            self.assertIn(t.emotion, EMOTIONS)
        self.assertEqual(pipe.frames_processed, 60)
        self.assertEqual(len(frames_sink), 60)
        self.assertEqual(validate_bridge_payload(frames_sink[0]), [])
        self.assertGreater(pipe.values_total, 0)
        self.assertGreater(pipe.saving_percent, 0.0)
        pipe.close()

    def test_calibration_flow_and_reset(self):
        class TiltEngine(BaseEngine):
            def process(self, frame, timestamp_ms):
                return FaceResult(found=True, blendshapes={"jawOpen": 0.5, "mouthSmileLeft": 0.1}, head_yaw=8.0, head_pitch=-2.0, head_roll=1.0)

        s = TrackerSettings()
        s.engine = "mock"
        s.ws_bridge_enabled = False
        s.enable_interpolation = False
        pipe = TrackerPipeline(s, TiltEngine(), senders_enabled=False)
        pipe.begin_calibration()
        for i in range(10):
            pipe.process_frame(None, i * 33, now=i / 30.0)
        self.assertTrue(pipe.end_calibration())
        self.assertTrue(pipe.calibrator.is_calibrated)
        self.assertEqual(len(s.calibration.get("head_offsets", {})), 3)
        # 두 번째 프레임(필터 안정 후)에서 정면 오프셋이 제거되어야 함
        pf = pipe.process_frame(None, 1000, now=2.0)
        self.assertAlmostEqual(pf.head_yaw, 0.0, delta=0.5)
        self.assertAlmostEqual(pf.head_pitch, 0.0, delta=0.2)
        pipe.reset_calibration()
        self.assertFalse(pipe.calibrator.is_calibrated)
        pf2 = pipe.process_frame(None, 1100, now=3.0)
        self.assertGreater(abs(pf2.head_yaw), 1.0)
        pipe.close()

    def test_vrchat_emotion_id_and_vmc_emotion_blends(self):
        rx, port = make_udp_receiver()
        try:
            class HappyEngine(BaseEngine):
                def process(self, frame, timestamp_ms):
                    return FaceResult(found=True, blendshapes={"mouthSmileLeft": 0.95, "mouthSmileRight": 0.95, "cheekSquintLeft": 0.5, "cheekSquintRight": 0.5})

            s = TrackerSettings()
            s.engine = "mock"
            s.ws_bridge_enabled = False
            s.vmc_port = port
            s.vrchat_port = port
            s.vrchat_enabled = True
            s.delta_threshold = 0.0
            s.output_hz = 60.0
            pipe = TrackerPipeline(s, HappyEngine(), senders_enabled=True)
            msgs = []
            for i in range(30):
                pipe.process_frame(None, int(i * 1000 / 60), now=i / 60.0)
                pipe.output_tick(now=i / 60.0 + 0.001)
                msgs += drain_udp_nowait(rx)
            msgs += drain_udp(rx, timeout=0.2)
            addresses = [m[0] for m in msgs]
            self.assertIn("/avatar/parameters/EmotionId", addresses)
            ids = [m[1][0] for m in msgs if m[0] == "/avatar/parameters/EmotionId"]
            self.assertIn(1, ids)  # happy
            joy_vals = [m[1][1] for m in msgs if m[0] == "/VMC/Ext/Blend/Val" and m[1][0] == "Joy"]
            self.assertTrue(joy_vals and max(joy_vals) > 0.5)
            self.assertEqual(pipe.last_tick.emotion, "happy")
            pipe.close()
        finally:
            rx.close()


# ===========================================================================
# 13. Safe updater
# ===========================================================================
def make_update_zip(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buf.getvalue()


class TestSafeUpdater(unittest.TestCase):
    def test_protection_rules(self):
        for p in ("config.json", "avatars/me.vrm", "logs/a.txt", "output/x.txt", "models/m.tflite", "me.png", "hero.vrm", "backups/x.py", "config.backup.json", "../evil.py", "data.json"):
            self.assertEqual(classify(p), "protected", p)
        for p in ("app.py", "run_tracker.bat", "README.md", "docs/index.html", "docs/app.js", "docs/styles.css", "tracker_core/config.py", "vtube-face-tracker-pc/app.py", "LICENSE", "THIRD_PARTY_LICENSES.txt"):
            self.assertEqual(classify(p), "allowed", p)
        self.assertFalse(is_protected("app.py"))
        self.assertTrue(is_protected("avatars/a.png"))

    def test_apply_update_zip_dry_run_and_real(self):
        z = make_update_zip(
            {
                "vtube-face-tracker-pc/app.py": "NEW APP",
                "vtube-face-tracker-pc/NEW.txt": "hello",
                "vtube-face-tracker-pc/config.json": '{"evil": true}',
                "vtube-face-tracker-pc/avatars/user.vrm": "EVIL VRM",
                "vtube-face-tracker-pc/logs/secret.txt": "EVIL",
                "vtube-face-tracker-pc/me.png": "EVIL PNG",
            }
        )
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "app"
            dest.mkdir()
            (dest / "app.py").write_text("OLD APP", encoding="utf-8")
            (dest / "config.json").write_text("ORIGINAL CONFIG", encoding="utf-8")
            # dry-run: 아무것도 바꾸지 않는다
            rep0 = apply_update_zip(z, dest, dry_run=True)
            self.assertTrue(rep0["ok"])
            self.assertEqual(rep0["updated"], ["app.py"])
            self.assertEqual(rep0["added"], ["NEW.txt"])
            self.assertIn("config.json", rep0["skipped_protected"])
            self.assertEqual((dest / "app.py").read_text(encoding="utf-8"), "OLD APP")
            self.assertFalse((dest / "NEW.txt").exists())
            # 실제 적용
            rep1 = apply_update_zip(z, dest, dry_run=False)
            self.assertTrue(rep1["ok"])
            self.assertEqual((dest / "app.py").read_text(encoding="utf-8"), "NEW APP")
            self.assertEqual((dest / "NEW.txt").read_text(encoding="utf-8"), "hello")
            self.assertEqual((dest / "config.json").read_text(encoding="utf-8"), "ORIGINAL CONFIG")
            self.assertFalse((dest / "avatars" / "user.vrm").exists())
            self.assertFalse((dest / "logs" / "secret.txt").exists())
            self.assertFalse((dest / "me.png").exists())
            self.assertIn("app.py", rep1["updated"])
            self.assertTrue(Path(rep1["backup_dir"]).is_dir())
            # 동일 파일은 unchanged
            rep2 = apply_update_zip(z, dest, dry_run=False)
            self.assertEqual(rep2["updated"], [])
            self.assertIn("app.py", rep2["unchanged"])
            # SHA-256 불일치 → 중단
            rep3 = apply_update_zip(z, dest, expected_sha256="0" * 64)
            self.assertFalse(rep3["ok"])
            self.assertFalse(rep3["sha256_verified"])
            # 손상 ZIP
            rep4 = apply_update_zip(b"not a zip", dest)
            self.assertFalse(rep4["ok"])

    def test_rollback_on_failure(self):
        z = make_update_zip({"app.py": "NEW APP", "b.py": "NEW B", "c.py": "NEW C"})
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td)
            (dest / "app.py").write_text("OLD APP", encoding="utf-8")
            (dest / "b.py").write_text("OLD B", encoding="utf-8")
            rep = apply_update_zip(z, dest, fail_inject_after=2)
            self.assertFalse(rep["ok"])
            self.assertTrue(rep["rolled_back"])
            self.assertEqual((dest / "app.py").read_text(encoding="utf-8"), "OLD APP")
            self.assertEqual((dest / "b.py").read_text(encoding="utf-8"), "OLD B")
            self.assertFalse((dest / "c.py").exists())

    def test_update_tracker_with_mock_release(self):
        z = make_update_zip({"vtube-face-tracker-pc/README.md": "NEW README", "vtube-face-tracker-pc/config.json": "EVIL"})
        sha = sha256_bytes(z)
        release_json = {
            "tag_name": "v1.0.1",
            "html_url": "https://example.invalid/rel",
            "assets": [
                {"name": "vtube-face-tracker-pc.zip", "browser_download_url": "https://example.invalid/dl.zip", "size": len(z), "digest": f"sha256:{sha}"},
                {"name": "other.txt", "browser_download_url": "https://example.invalid/o.txt", "size": 1},
            ],
        }
        parsed = parse_release(release_json)
        self.assertEqual(parsed["tag"], "v1.0.1")
        self.assertEqual(pick_zip_asset(parsed)["name"], "vtube-face-tracker-pc.zip")
        self.assertEqual(pick_zip_asset(parsed)["sha256"], sha)
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "config.json").write_text("KEEP", encoding="utf-8")
            rep = update_tracker(
                td,
                dry_run=False,
                http_json=lambda url: release_json,
                http_get=lambda url: z,
                current_version="1.0.0",
            )
            self.assertTrue(rep["ok"], rep)
            self.assertTrue(rep["sha256_verified"])
            self.assertEqual((Path(td) / "README.md").read_text(encoding="utf-8"), "NEW README")
            self.assertEqual((Path(td) / "config.json").read_text(encoding="utf-8"), "KEEP")
            # API 실패 시에도 예외 없이 오류 보고
            rep_err = update_tracker(td, http_json=lambda url: (_ for _ in ()).throw(RuntimeError("offline")), http_get=lambda url: z)
            self.assertFalse(rep_err["ok"])
            self.assertIn("offline", rep_err["error"])


# ===========================================================================
# 14. Diagnostic log masking
# ===========================================================================
class TestDiagnosticLog(unittest.TestCase):
    def test_mask_secrets(self):
        samples = [
            ("my key is " + "sk-" + "abcdefghijklmnop1234" + " ok", "sk-" + "abcdefghijklmnop1234"),
            ("Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig", "eyJhbGciOiJIUzI1NiJ9"),
            ("url?api_key=SUPERSECRET123&x=1", "SUPERSECRET123"),
            ('{"authenticationToken": "ABCDEF1234567890"}', "ABCDEF1234567890"),
            ("token=mysecrettoken12345", "mysecrettoken12345"),
            ("password: hunter2pass", "hunter2pass"),
            ("mail me at someone@example.com", "someone@example.com"),
        ]
        for text, secret in samples:
            masked = mask_secrets(text)
            self.assertNotIn(secret, masked, msg=f"{text!r} -> {masked!r}")
            self.assertIn("REDACTED", masked)
        self.assertEqual(mask_secrets("normal log line 123"), "normal log line 123")

    def test_mask_settings_and_write_log(self):
        data = {"vts_token": "tok-1234567890", "openai_api_key": "sk-" + "abcdefghijklmnop", "vmc_port": 39539, "nested": {"password": "pw"},
                "avatar_studio": {"openai_api_key": "sk-" + "zzzzzzzzzzzzzzzz", "openai_model": "gpt-image-1"}, "character_description": "blue cat"}
        masked = mask_settings_dict(data)
        self.assertEqual(masked["vts_token"], "[REDACTED]")
        self.assertEqual(masked["openai_api_key"], "[REDACTED]")
        self.assertEqual(masked["vmc_port"], 39539)
        self.assertEqual(masked["avatar_studio"]["openai_model"], "gpt-image-1")
        self.assertEqual(masked["avatar_studio"]["openai_api_key"], "[REDACTED]")
        s = TrackerSettings()
        s.vts_token = "SUPER-SECRET-VTS-TOKEN-987654"
        s.avatar_studio = {"openai_api_key": "sk-" + "supersecretapikey1234567890"}
        text = collect_diagnostics(s, extra_lines=["Authorization: Bearer abcdefghijklmnop"])
        self.assertNotIn("SUPER-SECRET-VTS-TOKEN-987654", text)
        self.assertNotIn("sk-" + "supersecretapikey1234567890", text)
        self.assertNotIn("abcdefghijklmnop", text)
        with tempfile.TemporaryDirectory() as td:
            path = write_diagnostic_log(td, settings=s, app_version="1.0.0", base_dir=td)
            content = Path(path).read_text(encoding="utf-8")
            self.assertIn("vtube-face-tracker-pc 진단 로그", content)
            self.assertNotIn("SUPER-SECRET-VTS-TOKEN-987654", content)
            self.assertRegex(Path(path).name, r"^diagnostic-\d{8}-\d{6}\.log$")


# ===========================================================================
# 15. Self-heal (manual only)
# ===========================================================================
class TestSelfHeal(unittest.TestCase):
    def test_checks_do_not_modify_and_fixes_repair(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            cfg = base / "config.json"
            cfg.write_text("{broken json", encoding="utf-8")
            checks = run_checks(base, cfg, port_checker=lambda p: p != 39539, package_checker=lambda name: name != "mediapipe")
            by_id = {c.id: c for c in checks}
            self.assertEqual(by_id["config"].status, "error")
            self.assertTrue(by_id["config"].fixable)
            self.assertEqual(by_id["dir:logs"].status, "warn")
            self.assertEqual(by_id["port:vmc"].status, "warn")
            self.assertIn("대체 포트 제안", by_id["port:vmc"].detail)
            self.assertEqual(by_id["port:vrchat"].status, "ok")
            self.assertEqual(by_id["model"].status, "warn")
            self.assertEqual(by_id["pkg:mediapipe"].status, "warn")
            self.assertEqual(by_id["pkg:numpy"].status, "ok")
            # run_checks 는 아무것도 만들지 않는다
            self.assertFalse((base / "logs").exists())
            self.assertEqual(cfg.read_text(encoding="utf-8"), "{broken json")
            # 사용자가 버튼을 눌렀을 때만 실행
            rep = apply_fixes(base, cfg, checks, now=time.time())
            self.assertTrue(rep["ok"])
            self.assertTrue((base / "logs").is_dir() and (base / "avatars").is_dir() and (base / "output").is_dir())
            data = json.loads(cfg.read_text(encoding="utf-8"))
            self.assertEqual(data["preset"], "standard")
            self.assertEqual(len(list(base.glob("config.json.broken-*"))), 1)
            self.assertIn("vmc", rep["suggested_ports"])
            self.assertTrue(any("복구" in a for a in rep["actions"]))
            # 두 번째 점검에서는 config ok
            checks2 = run_checks(base, cfg, port_checker=lambda p: True, package_checker=lambda n: True)
            self.assertEqual({c.id: c.status for c in checks2}["config"], "ok")

    def test_suggest_port(self):
        taken = {39539, 39540, 39541}
        self.assertEqual(suggest_port(39539, port_checker=lambda p: p not in taken), 39542)
        self.assertIsNone(suggest_port(39539, attempts=2, port_checker=lambda p: p not in taken))


# ===========================================================================
# 16. app.py --self-test --mock (subprocess end-to-end)
# ===========================================================================
class TestAppSelfTest(unittest.TestCase):
    def test_cli_self_test_json(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "config.json"
            proc = subprocess.run(
                [sys.executable, str(ROOT / "app.py"), "--self-test", "--mock", "--json", "--config", str(cfg)],
                capture_output=True, text=True, timeout=120, cwd=str(ROOT),
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("[OK]", proc.stdout)
            json_line = proc.stdout.strip().splitlines()[-1]
            rows = json.loads(json_line)
            self.assertEqual([r["preset"] for r in rows], ["low", "standard", "high"])
            for r in rows:
                self.assertEqual(r["frames_processed"], 60)
                self.assertEqual(r["frames_found"], 60)
                self.assertGreater(r["ticks"], 0)
                self.assertGreater(r["packets_sent"], 0)
            low, std, high = rows
            self.assertEqual((low["tier"], low["fps_in"], low["resolution"]), (12, 15, "320x240"))
            self.assertEqual((std["tier"], std["fps_in"], std["resolution"]), (24, 30, "480x360"))
            self.assertEqual((high["tier"], high["fps_in"], high["resolution"], high["openxr_shapes"]), (68, 60, "640x480", 68))
            self.assertGreater(low["saving_percent"], 85.0)   # 정지에 가까운 구간 델타 절감
            self.assertGreater(high["packets_per_sec"], low["packets_per_sec"])  # 고사양이 초당 패킷은 더 많음(정직한 비교)
            self.assertLess(low["values_total"], high["values_total"] * 3)  # 고사양이 4배 길이지만 값은 3배 미만


if __name__ == "__main__":
    unittest.main(verbosity=2)
