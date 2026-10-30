"""Seat-relative placement captured once, then held in tracking space."""
import math


DEFAULTS = {"width_m": 0.38, "right_m": 0.25, "down_m": 0.40, "distance_m": 0.62}
LIMITS = {"width_m": (0.15, 0.8), "right_m": (-0.8, 0.8),
          "down_m": (0.05, 1.0), "distance_m": (0.3, 1.5)}


def placement_settings(settings=None):
    result = dict(DEFAULTS)
    for key, (minimum, maximum) in LIMITS.items():
        value = float((settings or {}).get(key, result[key]))
        if not math.isfinite(value) or not minimum <= value <= maximum:
            raise ValueError(f"VR {key} must be between {minimum} and {maximum}")
        result[key] = value
    return result


def kneeboard_transform(head, settings):
    """Return an orthonormal OpenVR 3x4 transform facing the seated viewer.

    Placement follows the captured head yaw, ignoring pitch/roll so glancing
    down cannot move the panel underneath the seat. Later head motion does not
    modify this matrix; only explicit recentering captures another pose.
    """
    yaw = math.atan2(head[0][2], head[2][2])
    c, s = math.cos(yaw), math.sin(yaw)
    right, forward = settings["right_m"], settings["distance_m"]
    p = [head[0][3] + c * right - s * forward,
         head[1][3] - settings["down_m"],
         head[2][3] - s * right - c * forward]
    normal = [head[i][3] - p[i] for i in range(3)]
    length = math.sqrt(sum(v * v for v in normal))
    normal = [v / length for v in normal]
    horizontal = math.hypot(normal[0], normal[2])
    x = [normal[2] / horizontal, 0.0, -normal[0] / horizontal]
    y = [normal[1] * x[2], normal[2] * x[0] - normal[0] * x[2], -normal[1] * x[0]]
    return [[x[i], y[i], normal[i], p[i]] for i in range(3)]
