"""Generate a stereo stimulus and check Equalizer APO Benchmark WAV renders.

Use 'generate DIRECTORY' before rendering and 'check DIRECTORY' after saving
one WAV for each numbered preset with the same basename as its text file.
No audio device is opened. Requires NumPy.
"""

import argparse
import json
import wave
from pathlib import Path

import numpy as np

from build_official_eq_presets import BANDS, peaking_impulse, peaking_response
from decode_hrtf import write_wav

PROFILES = (
    "00-reference", "01-fps-eq", "02-dynamics", "03-fps-eq-dynamics",
)
FREQUENCIES = np.array([frequency for _, frequency in BANDS])
FACTORY_GAINS = (-10, -2, 6, 4, 0, -1, 2, 3, 2, 0)
PREAMP_DB = -13
LEVELS = (-42, -21, -9, -1)
FOOT_FREQUENCY = 2500


def make_stimulus(rate):
    half = np.arange(rate // 2) / rate
    second = np.arange(rate) / rate
    two_seconds = np.arange(rate * 2) / rate

    frequency_test = np.concatenate([
        10 ** (-42 / 20) * np.sin(2 * np.pi * frequency * half)
        for frequency in FREQUENCIES
    ])
    level_test = np.concatenate([
        10 ** (level / 20) * np.sin(2 * np.pi * 1000 * second) for level in LEVELS
    ])
    foot = 10 ** (-42 / 20) * np.sin(2 * np.pi * FOOT_FREQUENCY * two_seconds)
    foot *= np.clip(np.minimum(two_seconds - 0.3, 1.5 - two_seconds) / 0.01, 0, 1)

    burst_window = np.clip(
        np.minimum(two_seconds - 0.5, 0.9 - two_seconds) / 0.008, 0, 1
    )
    weapon = burst_window * (
        0.44 * np.sin(2 * np.pi * 190 * two_seconds)
        + 0.25 * np.sin(2 * np.pi * 610 * two_seconds)
    )
    random = np.random.default_rng(20261209)
    stress = random.standard_normal(rate)
    stress *= np.clip(np.minimum(second - 0.12, 0.88 - second) / 0.02, 0, 1)
    stress *= 0.98 / np.max(np.abs(stress))
    # A bounded input whose past samples align with the EQ impulse signs.
    impulse = peaking_impulse(FACTORY_GAINS, rate)
    aligned = 0.98 * np.sign(impulse[:rate // 2][::-1])
    peak_stress = np.concatenate((np.zeros(rate // 2), aligned, np.zeros(rate)))
    return np.column_stack((
        np.concatenate((frequency_test, level_test, foot, foot + 0.65 * weapon, stress, peak_stress)),
        np.concatenate((frequency_test, level_test, foot, foot + weapon, -stress, -peak_stress)),
    ))


def measure(directory, rate):
    def db(amplitude):
        return 20 * np.log10(np.maximum(amplitude, 1e-12))

    def tone_level(samples, start, stop, frequency):
        segment = samples[round(start * rate):round(stop * rate)]
        time = np.arange(len(segment)) / rate
        basis = np.column_stack((
            np.cos(2 * np.pi * frequency * time),
            np.sin(2 * np.pi * frequency * time),
        ))
        components = np.linalg.lstsq(basis, segment, rcond=None)[0]
        return db(np.linalg.norm(components, axis=0))

    expected_shape = make_stimulus(rate).shape
    levels_start = len(FREQUENCIES) / 2
    foot_start = levels_start + len(LEVELS)
    measured = {}
    for name in PROFILES:
        with wave.open(str(directory / (name + ".wav")), "rb") as source:
            if (source.getnchannels(), source.getframerate(), source.getsampwidth(),
                source.getnframes()) != (2, rate, 2, expected_shape[0]):
                raise ValueError(f"{name}: expected full-length, stereo PCM16 at {rate} Hz")
            output = np.frombuffer(source.readframes(expected_shape[0]), "<i2")
        if np.any((output == -32768) | (output == 32767)):
            raise ValueError(f"{name}: Benchmark output reached PCM16 limits")
        samples = output.reshape(expected_shape) / 32768.0
        if not np.all(np.isfinite(samples)):
            raise ValueError(f"{name}: invalid sample values")
        eq_levels = np.stack([
            tone_level(samples, i / 2 + 0.23, i / 2 + 0.48, frequency)
            for i, frequency in enumerate(FREQUENCIES)
        ])
        level_steps = np.stack([
            tone_level(samples, levels_start + i + 0.65, levels_start + i + 0.95, 1000)
            for i in range(len(LEVELS))
        ])
        foot_only = tone_level(samples, foot_start + 0.64, foot_start + 0.84, FOOT_FREQUENCY)
        foot_with_weapon = tone_level(
            samples, foot_start + 2.64, foot_start + 2.84, FOOT_FREQUENCY
        )
        foot_recovery = (
            tone_level(samples, foot_start + 3.16, foot_start + 3.36, FOOT_FREQUENCY)
            - tone_level(samples, foot_start + 1.16, foot_start + 1.36, FOOT_FREQUENCY)
        )
        measured[name] = (
            eq_levels, level_steps, foot_with_weapon - foot_only, foot_recovery,
            float(db(np.max(np.abs(samples)))),
        )

    ref_eq, ref_steps, _, _, _ = measured[PROFILES[0]]
    _, expected_eq = peaking_response(FACTORY_GAINS, freqs=FREQUENCIES, fs=rate)
    np.testing.assert_allclose(ref_eq, -42 + PREAMP_DB, atol=0.25)
    np.testing.assert_allclose(ref_steps, (np.array(LEVELS) + PREAMP_DB)[:, None]
                               + np.zeros(2), atol=0.2)
    summary = {}
    for i, name in enumerate(PROFILES):
        eq, steps, overlap, recovery, peak = measured[name]
        np.testing.assert_allclose(eq - ref_eq,
                                   np.broadcast_to(expected_eq[:, None], eq.shape)
                                   if i in (1, 3) else np.zeros_like(eq), atol=0.45)
        dynamic_slope = (steps[3] - steps[2]) / (LEVELS[3] - LEVELS[2])
        if i in (2, 3):
            np.testing.assert_allclose(dynamic_slope, 1 / 1.5, atol=0.06)
            if np.any((overlap > -2) | (overlap < -8)):
                raise ValueError(f"{name}: unexpected attenuation during the loud overlap")
            np.testing.assert_allclose(recovery, 0, atol=0.5)
        else:
            np.testing.assert_allclose(dynamic_slope, 1, atol=0.02)
            np.testing.assert_allclose(overlap, 0, atol=0.25)
        if peak > -2:
            raise ValueError(f"{name}: sample-peak headroom below 2 dB on test audio")

        summary[name] = {
            "measured_eq_relative_to_reference_db_left": np.round((eq - ref_eq)[:, 0], 2).tolist(),
            "step_output_peak_amplitude_dbfs_left": np.round(steps[:, 0], 2).tolist(),
            "loud_step_output_db_per_input_db": np.round(dynamic_slope, 3).tolist(),
            "foot_component_with_burst_relative_to_foot_only_db": np.round(overlap, 2).tolist(),
            "foot_component_after_release_relative_to_foot_only_db": np.round(recovery, 2).tolist(),
            "test_sample_peak_dbfs": round(peak, 2),
        }
    return {
        "sample_rate": rate,
        "frequency_tests_hz": FREQUENCIES.tolist(),
        "input_sine_level_steps_dbfs": LEVELS,
        "calculated_eq_max_boost_db": round(float(peaking_response(FACTORY_GAINS, fs=rate)[1].max()), 2),
        "presets": summary,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("generate", "check"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--rate", type=int, choices=(44100, 48000, 96000), default=48000)
    args = parser.parse_args()
    if args.action == "generate":
        args.directory.mkdir(parents=True, exist_ok=True)
        samples = make_stimulus(args.rate)
        output = args.directory / "stimulus.wav"
        write_wav(output, samples[:, 0], samples[:, 1], args.rate)
        print(output)
    else:
        print(json.dumps(measure(args.directory, args.rate), indent=2))


if __name__ == "__main__":
    main()
