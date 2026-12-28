"""纯标签核对可在未安装影像和投影库的环境中运行。"""

import unittest
from decimal import Decimal

from sa_data import band_labels


class BandLabels(unittest.TestCase):
    def test_RS_F02_supplied_names_are_not_edited_or_retained(self) -> None:
        names = [["NIR"], ["Red"]]
        extra = '[{"name":"B08"},{"name":"B04"}]'
        labels = band_labels.resolve(names, {"eo": "bands=" + extra}, extra, named_pair=True)
        self.assertEqual(labels.suggested, {"red_band": 2, "nir_band": 1})
        self.assertEqual(labels.names, [["NIR", "B08"], ["Red", "B04"]])
        self.assertEqual(names, [["NIR"], ["Red"]])
        labels.names[0].clear()
        labels.suggested.clear()
        again = band_labels.resolve(names, {}, None)
        self.assertEqual(again.suggested, {"red_band": 2, "nir_band": 1})
        self.assertIsNone(band_labels.mismatch(again.suggested, 2, 1))
        self.assertIn("标签不一致", band_labels.mismatch(again.suggested, 1, 2) or "")
        self.assertIsNone(band_labels.mismatch({}, 1, 2))

    def test_RS_F02_conflict_in_any_embedded_copy_requires_manual_review(self) -> None:
        copies = (
            '[{"name":"B04","name":"B08"},{}]',
            '[{"name":false},{}]',
            '[{"common_name":"nir"},{}]',
            '[{"name":"B08 // Near Infrared"},{}]',
            "[]",
            "[{},{}]" + " " * 32768,
        )
        for key in ("eo", "eo:bands", "namespace"):
            for data in copies:
                with self.subTest(key=key, data=data[:50]):
                    tags = {} if key == "namespace" else {key: ("bands=" if key == "eo" else "") + data}
                    labels = band_labels.resolve(
                        [["B04 Red"], ["B08 NIR"]],
                        tags,
                        data if key == "namespace" else None,
                        named_pair=True,
                    )
                    self.assertEqual(labels.suggested, {})
                    self.assertTrue(labels.reason)
        versions = band_labels.resolve(
            [["Red"], ["NIR"]], {"eo:bands": "[{},{}]"}, '[{"name":"Red"},{}]'
        )
        self.assertIn("多个不同版本", versions.reason)
        self.assertFalse(versions.suggested)

    def test_RS_F02_no_rounding_or_unrequested_sensor_code_inference(self) -> None:
        tags = {"PLATFORM": " Sentinel-2A "}
        wave = '[{"center_wavelength":0.8328},{"center_wavelength":0.66460}]'
        labels = band_labels.resolve([[], []], tags, wave)
        self.assertEqual(labels.suggested, {"red_band": 2, "nir_band": 1})
        self.assertEqual(labels.centers_um[2], Decimal("0.66460"))
        self.assertFalse(band_labels.resolve([[], []], {}, wave).suggested)
        self.assertFalse(band_labels.resolve([["B04"], ["B08"]], tags, None).suggested)
        near = wave.replace("0.66460", "0.66460000000000000001")
        self.assertFalse(band_labels.resolve([["NIR"], ["Red"]], tags, near).suggested)
        swapped = [["B08 Red"], ["B04 NIR"]]
        self.assertFalse(band_labels.resolve(swapped, tags, None).suggested)
        self.assertEqual(
            band_labels.resolve(swapped, {}, None).suggested, {"red_band": 1, "nir_band": 2}
        )
        self.assertFalse(band_labels.resolve(swapped, {}, None, named_pair=True).suggested)

    def test_RS_F02_unrecognized_labels_do_not_hide_a_conflict(self) -> None:
        for value in ("B08 NIR reflectance", "B08 NIR".rjust(97), "NIR or Red", "NIR / B04"):
            for named in (True, False):
                with self.subTest(value=value, named=named):
                    info = band_labels.resolve(
                        [["B04 Red", value], ["B08 NIR"]], {}, None, named_pair=named
                    )
                    self.assertFalse(info.suggested)
                    self.assertIn("第 1 层", info.reason)
