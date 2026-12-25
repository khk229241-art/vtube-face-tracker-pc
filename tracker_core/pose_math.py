"""Pure-Python 3D rotation helpers (no numpy dependency).

Coordinate assumptions
----------------------
* Engine euler angles (yaw/pitch/roll, degrees) are the *calibrated* head
  orientation relative to a frontal neutral pose (0, 0, 0).
* VMC quaternion uses Unity's left-handed convention with the axis order
  qy(yaw) * qx(pitch) * qz(roll), returned as (x, y, z, w) which is exactly
  what `/VMC/Ext/Bone/Pos` expects for the `Head` bone.
"""

from __future__ import annotations

import math
from typing import Iterable, Sequence, Tuple

Quat = Tuple[float, float, float, float]


def clamp(value: float, lo: float, hi: float) -> float:
    return lo if value < lo else hi if value > hi else value


def is_finite_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def sanitize_float(value: object, default: float = 0.0) -> float:
    return float(value) if is_finite_number(value) else default


def euler_from_matrix(R: Sequence[Sequence[float]]) -> Tuple[float, float, float]:
    """Extract (yaw, pitch, roll) in degrees from a 3x3 rotation matrix.

    Decomposition: R = Rz(roll) @ Ry(yaw) @ Rx(pitch) (column-vector convention).
    Works with nested lists or numpy arrays. Non-finite entries fall back to 0.
    """
    try:
        r20 = float(R[2][0])
        r21 = float(R[2][1])
        r22 = float(R[2][2])
        r10 = float(R[1][0])
        r00 = float(R[0][0])
    except (TypeError, IndexError, ValueError):
        return 0.0, 0.0, 0.0
    if not all(math.isfinite(v) for v in (r20, r21, r22, r10, r00)):
        return 0.0, 0.0, 0.0
    yaw = math.degrees(math.asin(clamp(-r20, -1.0, 1.0)))
    pitch = math.degrees(math.atan2(r21, r22))
    roll = math.degrees(math.atan2(r10, r00))
    return yaw, pitch, roll


def quat_multiply(a: Quat, b: Quat) -> Quat:
    """Hamilton product for (x, y, z, w) quaternions."""
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def quat_normalize(q: Iterable[float]) -> Quat:
    x, y, z, w = [sanitize_float(v) for v in q]
    n = math.sqrt(x * x + y * y + z * z + w * w)
    if n < 1e-12 or not math.isfinite(n):
        return (0.0, 0.0, 0.0, 1.0)
    return (x / n, y / n, z / n, w / n)


def quat_from_axis_angle(axis: Tuple[float, float, float], angle_rad: float) -> Quat:
    s = math.sin(angle_rad / 2.0)
    c = math.cos(angle_rad / 2.0)
    return (axis[0] * s, axis[1] * s, axis[2] * s, c)


def quat_from_euler(yaw_deg: float, pitch_deg: float, roll_deg: float) -> Quat:
    """Build a VMC/Unity style quaternion from yaw(Y) * pitch(X) * roll(Z)."""
    yaw = math.radians(sanitize_float(yaw_deg))
    pitch = math.radians(sanitize_float(pitch_deg))
    roll = math.radians(sanitize_float(roll_deg))
    qy = quat_from_axis_angle((0.0, 1.0, 0.0), yaw)
    qx = quat_from_axis_angle((1.0, 0.0, 0.0), pitch)
    qz = quat_from_axis_angle((0.0, 0.0, 1.0), roll)
    return quat_normalize(quat_multiply(quat_multiply(qy, qx), qz))


def quat_rotate_vector(q: Quat, v: Tuple[float, float, float]) -> Tuple[float, float, float]:
    """Rotate vector v by quaternion q (x, y, z, w)."""
    qx, qy, qz, qw = quat_normalize(q)
    vx, vy, vz = v
    # t = 2 * cross(q.xyz, v)
    tx = 2.0 * (qy * vz - qz * vy)
    ty = 2.0 * (qz * vx - qx * vz)
    tz = 2.0 * (qx * vy - qy * vx)
    return (
        vx + qw * tx + (qy * tz - qz * ty),
        vy + qw * ty + (qz * tx - qx * tz),
        vz + qw * tz + (qx * ty - qy * tx),
    )
