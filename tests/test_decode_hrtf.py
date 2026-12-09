import ctypes
import ctypes.util
import importlib.util
import os
import shutil
import struct
import subprocess
import tempfile
import sys
import unittest
from pathlib import Path

from decode_hrtf import load, write_wav
from hrir_to_irs import read_all, write_irs


LEFT = (0.0, 1.25, -0.25) + (0.0,) * 258
RIGHT = (0.0, 0.0, 0.5) + (0.0,) * 258


def sample_container():
    # Geometry and header values come from the original LISTEN file format,
    # independently of the production decoder constants.
    header = bytearray(400)
    struct.pack_into("<I", header, 0, 1)
    struct.pack_into("<I", header, 8, 151888)
    struct.pack_into("<2I", header, 48, 48000, 2)
    frame = struct.pack("<522f", *(LEFT + RIGHT))
    return bytes(header) + struct.pack("<4I", 305, 0, 2104, 16) + frame + (
        struct.pack("<4I", 305, 0, 2104, 16) + bytes(2088)
    ) * 70 + struct.pack("<4I", 305, 0, 0, 16) + bytes(2088)


def setUpModule():
    if os.environ.get("NAHIMIC_REQUIRE_TEST_TOOLS") == "1":
        for name, present in (
            ("ffmpeg", shutil.which("ffmpeg")),
            ("sofar", importlib.util.find_spec("sofar")),
            ("libmysofa", ctypes.util.find_library("mysofa")),
        ):
            if not present:
                raise RuntimeError(f"Missing required test dependency: {name}")


class HrirExportTests(unittest.TestCase):
    def test_stereo_float_wav_structure(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.wav"
            write_wav(path, (0.125, -0.5, 1.25), (0, 0.75, -0.25))
            wav = path.read_bytes()

        self.assertEqual(wav[:4], b"RIFF")
        self.assertEqual(wav[8:12], b"WAVE")
        self.assertEqual(struct.unpack_from("<I", wav, 4)[0], len(wav) - 8)
        offset = 12
        chunks = {}
        while offset < len(wav):
            name, length = struct.unpack_from("<4sI", wav, offset)
            self.assertNotIn(name, chunks)
            end = offset + 8 + length
            self.assertLessEqual(end, len(wav))
            chunks[name] = wav[offset + 8:end]
            offset = end + length % 2
        self.assertEqual(offset, len(wav))
        self.assertEqual(struct.unpack("<HHIIHHH", chunks[b"fmt "]),
                         (3, 2, 48000, 384000, 8, 32, 0))
        self.assertEqual(struct.unpack("<I", chunks[b"fact"]), (3,))
        self.assertEqual(struct.unpack("<6f", chunks[b"data"]),
                         (0.125, 0, -0.5, 0.75, 1.25, -0.25))

    def test_mismatched_channels_fail_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.wav"
            path.write_bytes(b"previous export")
            with self.assertRaises(ValueError):
                write_wav(path, (0, 0.5), (0,))
            self.assertEqual(path.read_bytes(), b"previous export")

    def test_bad_header_and_garbage_hex_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.hex"
            source = bytearray(sample_container())
            struct.pack_into("<I", source, 48, 44100)
            path.write_bytes(source)
            with self.assertRaisesRegex(ValueError, "audio format"):
                load(path)
            path.write_bytes(b"0x01,\nnot-a-byte\n")
            with self.assertRaisesRegex(ValueError, "malformed ASCII"):
                load(path)

    def test_export_cli_retains_existing_output(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.bin"
            source.write_bytes(sample_container())
            command = [sys.executable, "-m", "decode_hrtf", "wav", str(source), "0"]
            result = subprocess.run([*command, str(source)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(source.read_bytes(), sample_container())
            self.assertIn("File exists", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    @unittest.skipUnless(shutil.which("ffmpeg"), "independent WAV reader requires FFmpeg")
    def test_irs_round_trip_through_ffmpeg(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "sample.hex"
            source.write_bytes(b"\n".join(b"0x%02x," % byte for byte in sample_container()))
            channels = read_all(source)
            irs = Path(directory) / "sample.irs"
            write_irs(irs, *channels[0])
            render = subprocess.run(
                ["ffmpeg", "-v", "error", "-i", str(irs), "-f", "f32le", "-"],
                capture_output=True, check=True,
            )

        self.assertEqual(channels.shape, (72, 2, 261))
        self.assertEqual(len(render.stdout), 2088)
        self.assertEqual(list(struct.iter_unpack("<ff", render.stdout)),
                         list(zip(LEFT, RIGHT, strict=True)))

    @unittest.skipUnless(importlib.util.find_spec("sofar"), "SOFA export requires sofar")
    def test_sofa_passes_netcdf_and_playback_reader(self):
        import numpy as np
        import sofar
        from netCDF4 import Dataset
        from hrir_to_sofa import read_hrirs, write_sofa

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.bin"
            source.write_bytes(sample_container())
            path = Path(directory) / "sample.sofa"
            write_sofa(path, *read_hrirs(source), "Synthetic regression")
            sofar.read_sofa(str(path), verify=True)
            with Dataset(path) as output:
                np.testing.assert_array_equal(output["Data.Delay"][:], [[0, 0]])
                np.testing.assert_array_equal(output["Data.IR"][0], [LEFT, RIGHT])
                self.assertEqual(output["Data.IR"].shape, (72, 2, 261))

            library = ctypes.util.find_library("mysofa")
            if library:
                reader = ctypes.CDLL(library)
                reader.mysofa_load.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
                reader.mysofa_load.restype = ctypes.c_void_p
                reader.mysofa_check.argtypes = [ctypes.c_void_p]
                reader.mysofa_free.argtypes = [ctypes.c_void_p]
                status = ctypes.c_int()
                handle = reader.mysofa_load(bytes(path), ctypes.byref(status))
                self.assertTrue(handle, f"libmysofa load returned {status.value}")
                try:
                    self.assertEqual(reader.mysofa_check(handle), 0)
                finally:
                    reader.mysofa_free(handle)


if __name__ == "__main__":
    unittest.main()
