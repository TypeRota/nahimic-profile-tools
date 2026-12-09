import importlib.util
import struct
import tempfile
import unittest
from pathlib import Path

from decode_hrtf import write_wav
from hrir_to_irs import read_all, write_irs


class HrirExportTests(unittest.TestCase):
    def test_stereo_float_wav_contains_exact_interleaved_samples(self):
        left = (0.125, -0.5, 1.25)
        right = (0.0, 0.75, -0.25)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "az090.wav"
            write_wav(path, left, right)
            wav = path.read_bytes()

        self.assertEqual(wav[:4], b"RIFF")
        self.assertEqual(struct.unpack_from("<I", wav, 4)[0], len(wav) - 8)
        self.assertEqual(wav[8:16], b"WAVEfmt ")
        self.assertEqual(struct.unpack_from("<IHHIIHH", wav, 16),
                         (16, 3, 2, 48000, 384000, 8, 32))
        self.assertEqual(wav[36:40], b"fact")
        self.assertEqual(struct.unpack_from("<II", wav, 40), (4, 3))
        self.assertEqual(wav[48:52], b"data")
        self.assertEqual(struct.unpack_from("<I", wav, 52)[0], 24)
        self.assertEqual(len(wav), 56 + 24)
        self.assertEqual(struct.unpack_from("<6f", wav, 56),
                         (0.125, 0.0, -0.5, 0.75, 1.25, -0.25))

    def test_mismatched_channels_fail_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "az000.wav"
            path.write_bytes(b"previous export")
            with self.assertRaises(ValueError):
                write_wav(path, (0.0, 0.5), (0.0,))
            self.assertEqual(path.read_bytes(), b"previous export")

    def test_irs_uses_same_format_and_preserves_full_source_frame_count(self):
        left = (0.0, 1.25, -0.25) + (0.0,) * 258
        right = (0.0, 0.0, 0.5) + (0.0,) * 258
        record = bytes(16) + struct.pack("<522f", *(left + right))
        source = bytes(400) + record

        with tempfile.TemporaryDirectory() as directory:
            hex_file = Path(directory) / "sample.hex"
            hex_file.write_text("".join(f"0x{byte:02x},\r\n" for byte in source),
                                encoding="ascii")
            channels = read_all(hex_file)
            path = Path(directory) / "az000.irs"
            write_irs(path, *channels[0])
            irs = path.read_bytes()

        self.assertEqual(channels.shape, (1, 2, 261))
        self.assertEqual(struct.unpack_from("<H", irs, 20)[0], 3)
        self.assertEqual(struct.unpack_from("<I", irs, 44)[0], 261)
        self.assertEqual(struct.unpack_from("<I", irs, 52)[0], 2088)
        self.assertEqual(len(irs), 2144)
        self.assertEqual(struct.unpack_from("<6f", irs, 56),
                         (0.0, 0.0, 1.25, 0.0, -0.25, 0.5))

    @unittest.skipUnless(importlib.util.find_spec("h5py"), "SOFA export requires h5py")
    def test_sofa_preserves_onset_without_adding_external_delay(self):
        import h5py
        from hrir_to_sofa import read_hrirs, write_sofa

        left = (0.0, 0.0, 0.5) + (0.0,) * 258
        right = (0.0, 0.0, 0.0, 0.25) + (0.0,) * 257
        metadata = dict.fromkeys(
            ("title", "origin", "database", "license", "history", "references", "author", "comment"),
            "Synthetic regression sample",
        )
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.bin"
            source.write_bytes(bytes(416) + struct.pack("<522f", *(left + right)))
            path = Path(directory) / "export.sofa"
            write_sofa(path, *read_hrirs(source), metadata)
            with h5py.File(path) as output:
                self.assertEqual(output["Data.Delay"][...].tolist(), [[0.0, 0.0]])
                self.assertEqual(output["Data.IR"][0, 0, :].tolist(), list(left))
                self.assertEqual(output["Data.IR"][0, 1, :].tolist(), list(right))


if __name__ == "__main__":
    unittest.main()
