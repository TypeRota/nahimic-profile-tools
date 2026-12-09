#!/usr/bin/env python3
"""Compare real FFmpeg processors on deterministic overlapping FPS proxies.

All paths share the delivered FPS EQ and preamp approximation. This is a
controlled comparison, not a measurement of a game, preset, or hearing.
"""

import json
import subprocess

import numpy as np

from build_official_eq_presets import BANDS, Q
from validate_headphone_presets import FACTORY_GAINS, PREAMP_DB

RATE = 48000
FRAMES = RATE * 2
START = RATE // 2
PROCESSORS = {
    "fps_eq": "anull",
    "broadband": "acompressor=threshold=0.019952623:ratio=1.5:attack=3:release=50:detection=rms",
    "bass_multiband": (
        "acrossover=split=500:order=4th[lo][hi];"
        "[lo]acompressor=threshold=0.0202:ratio=2:attack=2:release=45:detection=peak[lc];"
        "[lc][hi]amix=inputs=2:normalize=0"
    ),
    "bass_dynamic_eq": (
        "adynamicequalizer=threshold=0.006:dfrequency=240:dqfactor=0.7:"
        "tfrequency=240:tqfactor=0.7:attack=1:release=35:ratio=8:range=6:mode=cutabove"
    ),
    "transient_limiter": "alimiter=limit=0.114:attack=1:release=20:level=0:latency=0",
}
CASES = (
    ("low_burst_high_step", 220, 2300),
    ("low_burst_low_step", 220, 240),
    ("high_burst_high_step", 2400, 2300),
    ("high_burst_low_step", 2400, 240),
    ("mid_burst_mid_step", 850, 980),
)


def render(audio, graph):
    command = ["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "1",
               "-i", "pipe:0", "-filter_complex", graph, "-f", "f32le", "pipe:1"]
    process = subprocess.run(command, input=np.asarray(audio, "<f4").tobytes(),
                             capture_output=True)
    if process.returncode:
        raise RuntimeError(process.stderr.decode(errors="replace"))
    result = np.frombuffer(process.stdout, "<f4").astype(float)
    if len(result) != FRAMES or not np.all(np.isfinite(result)):
        raise ValueError("Renderer did not return one finite sample per input frame")
    return result


def source(rng, center, length, attack, decay, peak):
    freq = np.fft.rfftfreq(length, 1 / RATE)
    spectrum = np.fft.rfft(rng.standard_normal(length))
    width = np.maximum(freq, 1) / center
    spectrum *= np.exp(-0.5 * (np.log2(width) / 0.55) ** 2)
    time = np.arange(length) / RATE
    source = np.fft.irfft(spectrum, n=length)
    source *= np.minimum(time / attack, 1) * np.exp(-time / decay)
    source *= np.minimum(np.arange(length, 0, -1) / (0.005 * RATE), 1)
    full = np.zeros(FRAMES)
    full[START:START + length] = peak * source / np.max(np.abs(source))
    return full


def db(value):
    return 20 * np.log10(np.maximum(value, 1e-12))


def peak_4x(signal):
    spectrum = np.fft.rfft(signal)
    spectrum[-1] *= 0.5
    return float(db(np.max(np.abs(np.fft.irfft(spectrum, n=4 * len(signal)) * 4))))


def spectral_deviation(reference, observed):
    frequency = np.fft.rfftfreq(len(reference), 1 / RATE)
    bins = (frequency >= 60) & (frequency <= 12000)
    p0 = np.abs(np.fft.rfft(reference))[bins] ** 2
    p1 = np.abs(np.fft.rfft(observed))[bins] ** 2
    edges = np.geomspace(60, 12001, 22)
    baseline = np.histogram(frequency[bins], edges, weights=p0)[0]
    candidate = np.histogram(frequency[bins], edges, weights=p1)[0]
    included = baseline >= baseline.max() / 1000
    baseline = baseline[included]
    candidate = candidate[included]
    shape_delta = db(np.sqrt(candidate / candidate.sum())) - db(np.sqrt(baseline / baseline.sum()))
    return float(np.sqrt(np.average(shape_delta ** 2, weights=baseline)))


def main():
    eq = [f"volume={PREAMP_DB}dB", *(
        f"equalizer=f={frequency:g}:t=q:w={Q:g}:g={gain:g}"
        for (_, frequency), gain in zip(BANDS, FACTORY_GAINS, strict=True) if gain
    )]
    base_graph = ",".join(eq)
    measure_window = slice(START, START + int(0.085 * RATE))
    probe = np.zeros(FRAMES)
    probe[START] = 0.002
    base_probe = render(probe, base_graph)
    cases = []
    for case, gun_hz, foot_hz in CASES:
        for seed in (2, 19, 47):
            rng = np.random.default_rng(seed)
            gun = render(source(rng, gun_hz, RATE // 5, 0.001, 0.054, 0.96), base_graph)
            foot = render(source(rng, foot_hz, RATE // 6, 0.006, 0.055, 0.048), base_graph)
            cases.append((case, seed, gun, foot))

    rows = []
    for method, filter_graph in PROCESSORS.items():
        delta = int(np.argmax(np.abs(render(base_probe, filter_graph)))) - START
        shifted = slice(measure_window.start + delta, measure_window.stop + delta)
        for case, seed, gun, foot in cases:
            plus = render(gun + foot, filter_graph)
            minus = render(gun - foot, filter_graph)
            gun_estimate = (plus + minus)[shifted] / 2
            foot_estimate = (plus - minus)[shifted] / 2
            dry_gun, dry_foot = gun[measure_window], foot[measure_window]
            dry_norm = np.linalg.norm(dry_foot)
            out_norm = np.linalg.norm(foot_estimate)
            rows.append({
                "method": method, "case": case, "seed": seed,
                "gun_peak_attenuation_db": round(float(db(
                    np.max(np.abs(dry_gun)) / np.max(np.abs(gun_estimate))
                )), 2),
                "foot_retention_db": round(float(db(out_norm / dry_norm)), 2),
                "foot_waveform_correlation": round(float(
                    np.dot(foot_estimate, dry_foot) / (out_norm * dry_norm)
                ), 3),
                "gun_spectral_deviation_db": round(spectral_deviation(dry_gun, gun_estimate), 2),
                "impulse_peak_delay_ms": round(delta * 1000 / RATE, 3),
                "output_peak_4x_dbtp_estimate": round(peak_4x(plus), 2),
            })
    print(json.dumps({"sample_rate": RATE, "rows": rows}, indent=2))


if __name__ == "__main__":
    main()
