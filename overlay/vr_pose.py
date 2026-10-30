"""Seat-relative placement captured once, then held in tracking space."""
import math


DEFAULTS = {"width_m": 0.38, "right_m": 0.25, "down_m": 0.40, "distance_m": 0.62}
LIMITS = {"width_m": (0.15, 1.2), "right_m": (-1.5, 1.5),
          "down_m": (-0.8, 1.2), "distance_m": (0.3, 2.0)}


def bounded(key, value):
    low, high = LIMITS[key]
    return max(low, min(high, value))


def moved_placement(start, head, pose, dx, dy, pixel_width):
    """Translate along the captured board plane, then express in seat axes."""
    meters_per_pixel = start["width_m"] / max(1, pixel_width)
    p = [pose[i][3] + (pose[i][0] * dx - pose[i][1] * dy) * meters_per_pixel
         for i in range(3)]
    yaw = math.atan2(head[0][2], head[2][2])
    c, s = math.cos(yaw), math.sin(yaw)
    x, z = p[0] - head[0][3], p[2] - head[2][3]
    return {**start, "right_m": bounded("right_m", c*x - s*z),
            "down_m": bounded("down_m", head[1][3] - p[1]),
            "distance_m": bounded("distance_m", -s*x - c*z)}


def resized_width(start_width, dx, dy, pixel_width, pixel_height):
    """Resize uniformly about the center using a diagonal corner drag."""
    denominator = max(1, pixel_width**2 + pixel_height**2)
    factor = max(0.05, 1 + 2 * (dx*pixel_width + dy*pixel_height) / denominator)
    return bounded("width_m", start_width * factor)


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
