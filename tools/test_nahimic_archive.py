import base64
import json
import struct
import tempfile
import unittest
from pathlib import Path

from nahimic_archive import read_eq, read_fir, read_nsx


class ArchiveBoundaryTests(unittest.TestCase):
    def test_nsx_supports_both_value_spellings_and_multiple_identifiers(self):
        parsed = read_nsx(b"""<nhSettings><Settings>
            <kSet_CompressorState Value="1"/>
            <kSet_Compressor1ReleaseSec><Value>0.15</Value></kSet_Compressor1ReleaseSec>
            </Settings><Data><HWID><Value>subsys_17AA</Value><Value>subsys_1234</Value>
            </HWID></Data></nhSettings>""")
        self.assertEqual(parsed["Settings"], {
            "kSet_CompressorState": ["1"], "kSet_Compressor1ReleaseSec": ["0.15"],
        })
        self.assertEqual(parsed["Data"]["HWID"], ["subsys_17AA", "subsys_1234"])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            read_nsx(b"<nhSettings><Settings><a Value='1'/><a Value='0'/></Settings></nhSettings>")

    def test_fir_rejects_unknown_geometry_and_preserves_float_bytes(self):
        good = struct.pack("<2048f", 1.25, *([0] * 2047))
        raw, taps = read_fir([base64.b64encode(good).decode()], "left")
        self.assertEqual(raw, good)
        self.assertEqual(taps[0], 1.25)
        with self.assertRaisesRegex(ValueError, "length"):
            read_fir([base64.b64encode(good[:-4]).decode()], "left")
        bad = struct.pack("<f", float("nan")) + good[4:]
        with self.assertRaisesRegex(ValueError, "non-finite"):
            read_fir([base64.b64encode(bad).decode()], "left")

    def test_ui_eq_requires_known_keys_and_numeric_gain_types(self):
        keys = ("32Hz", "64Hz", "125Hz", "250Hz", "500Hz", "1kHz", "2kHz",
                "4kHz", "8kHz", "16kHz")
        data = {f"EQ{frequency}GainDB": index for index, frequency in enumerate(keys)}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "curve.json"
            path.write_text(json.dumps(data, sort_keys=True), encoding="utf-8")
            self.assertEqual(read_eq(path), list(range(10)))
            data["EQ1kHzGainDB"] = True
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "numeric"):
                read_eq(path)
            del data["EQ1kHzGainDB"]
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "ten"):
                read_eq(path)


if __name__ == "__main__":
    unittest.main()
