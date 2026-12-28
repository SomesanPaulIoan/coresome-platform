"""The advertised native take choices and the backend must agree on each exact scope."""
import unittest

from coresome import creator_capabilities as caps


class DurationTests(unittest.TestCase):
    def test_native_size_is_authoritative_even_for_custom_inputs(self):
        for scope in caps.VIDEO_SCOPES:
            with self.subTest(renderer=scope.renderer):
                profile = caps.capability(scope.renderer, studio=True)
                for row in profile["native_sizes"]:
                    width, height = row["size"]
                    for frames in row["frames"]:
                        settings = caps.studio_resolution(
                            dict(aspect="custom", width=width, height=height, length=frames), scope.renderer)
                        self.assertEqual((settings["width"], settings["height"], settings["length"]),
                                         (width, height, frames))
                for width, height, frames in [(832, 468, 49), (832, 468, 121), (1280, 720, 81),
                                              (1280, 720, 121), (1920, 1088, 9), (832, 480, 161)]:
                    with self.assertRaises(ValueError):
                        caps.studio_resolution(
                            dict(aspect="custom", width=width, height=height, length=frames), scope.renderer)

    def test_exact_native_profiles(self):
        for scope in caps.VIDEO_SCOPES:
            controls = caps.studio_controls(scope.renderer, storyboard=True, voices=[])
            manifest = {tuple(row["size"]): row["frames"] for row in controls["native_sizes"]}
            for preset in controls["presets"]:
                size = preset["native"]
                for frames in (49, 81, 121, 161, 193, 241, 321):
                    with self.subTest(renderer=scope.renderer, preset=preset["id"], frames=frames):
                        body = {"aspect": preset["id"], "length": frames}
                        if frames not in manifest[size]:
                            with self.assertRaises(ValueError):
                                caps.studio_resolution(body, scope.renderer)
                        else:
                            actual = caps.studio_resolution(body, scope.renderer)
                            self.assertEqual((actual["width"], actual["height"], actual["length"]), (*size, frames))
            if scope.model_id == caps.A14B_SCOPE:
                by_count = {4: (49, 81, 121), 5: (49, 81), 6: (49, 81)}
                self.assertEqual(manifest[(832, 480)], by_count[scope.count])
                self.assertEqual(manifest.get((1280, 720)), (49,) if scope.count == 4 else None)
                with self.assertRaises(ValueError):
                    caps.studio_resolution({"aspect": "16:9 HD", "length": 121}, scope.renderer)
