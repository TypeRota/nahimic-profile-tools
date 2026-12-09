import base64
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from nahimic_archive import inspect_nsx, read_eq, read_fir, read_nsx


def setUpModule():
    if os.environ.get("NAHIMIC_REQUIRE_TEST_TOOLS") == "1":
        for tool in ("cabextract", "gcab"):
            if not shutil.which(tool):
                raise RuntimeError(f"Missing required test dependency: {tool}")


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

    @unittest.skipUnless(shutil.which("gcab") and shutil.which("cabextract"),
                         "cabinet round trip requires gcab and cabextract")
    def test_cab_and_directory_reports_match(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "AudioProfiles"
            nested.mkdir()
            member = nested / "Gaming.nsx"
            member.write_bytes(b'<nhSettings><Settings><kSet_CompressorState Value="0"/>'
                               b'</Settings></nhSettings>')
            cabinet = root / "synthetic.cab"
            subprocess.run(["gcab", "-c", cabinet.name, "AudioProfiles/Gaming.nsx"],
                           cwd=root, check=True, capture_output=True)
            direct = inspect_nsx(root)
            extracted = inspect_nsx(cabinet, "AudioProfiles/Gaming.nsx")
            self.assertEqual(direct, extracted)
            self.assertEqual(extracted[0]["settings"], {"kSet_CompressorState": ["0"]})

    def test_invalid_eq_cli_prints_diagnostic_without_traceback(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.json"
            path.write_text("{}", encoding="utf-8")
            result = subprocess.run([sys.executable, "-m", "nahimic_archive", "convert-eq",
                                     str(path), "apo"], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("ten Nahimic UI EQ slider keys", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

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
