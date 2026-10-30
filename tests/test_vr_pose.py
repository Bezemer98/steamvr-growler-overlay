import math
import unittest
from overlay.vr_pose import kneeboard_transform, placement_settings


class PlacementTests(unittest.TestCase):
    def test_knee_position_and_orthonormal_facing(self):
        head = [[1, 0, 0, 2], [0, 1, 0, 1.3], [0, 0, 1, 3]]
        m = kneeboard_transform(head, placement_settings())
        self.assertAlmostEqual(m[0][3], 2.25)
        self.assertAlmostEqual(m[1][3], 0.9)
        self.assertAlmostEqual(m[2][3], 2.38)
        for a in range(3):
            for b in range(3):
                self.assertAlmostEqual(sum(m[i][a] * m[i][b] for i in range(3)), int(a == b))
        self.assertGreater(m[1][2], 0)  # Face tilts up toward the viewer.
        self.assertGreater(m[2][2], 0)

    def test_captured_yaw_rotates_position_without_pitching_down(self):
        head = [[0, 0, 1, 0], [0, 1, 0, 1.2], [-1, 0, 0, 0]]
        m = kneeboard_transform(head, placement_settings())
        self.assertAlmostEqual(m[0][3], -0.62)
        self.assertAlmostEqual(m[2][3], -0.25)
        self.assertAlmostEqual(m[1][3], 0.8)

    def test_bad_or_nonfinite_placement_is_rejected(self):
        for values in ({"width_m": 8}, {"distance_m": 0}, {"down_m": float('nan')}):
            with self.assertRaises(ValueError):
                placement_settings(values)
