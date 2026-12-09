#!/usr/bin/env python3
"""Inspect supported Nahimic samples and convert explicitly selected EQ or FIR data."""

import argparse
import base64
import hashlib
import json
import math
import re
import struct
import subprocess
from pathlib import Path
from xml.etree import ElementTree

from build_official_eq_presets import BANDS, Q, build_preset, peaking_impulse
from decode_hrtf import AZIMUTHS, EAR_TAPS, global_header, load, write_wav

FIR_KEYS = ("kSet_DeviceOptimizationFilterFL", "kSet_DeviceOptimizationFilterFR")


def read_nsx(raw):
    root = ElementTree.fromstring(raw)
    if root.tag != "nhSettings":
        raise ValueError(f"Unsupported NSX root: {root.tag}")
    sections = {}
    for section in root:
        if section.tag not in ("Settings", "Data") or section.tag in sections:
            raise ValueError(f"Unsupported or duplicate NSX section: {section.tag}")
        fields = {}
        for entry in section:
            if entry.tag in fields:
                raise ValueError(f"Duplicate NSX field: {entry.tag}")
            values = [value.text or "" for value in entry.findall("Value")]
            if "Value" in entry.attrib:
                values.insert(0, entry.attrib["Value"])
            if not values or any(child.tag != "Value" for child in entry):
                raise ValueError(f"Unsupported NSX value layout: {entry.tag}")
            fields[entry.tag] = values
        sections[section.tag] = fields
    return sections


def read_fir(values, key):
    if len(values) != 1:
        raise ValueError(f"{key}: expected one encoded channel")
    payload = base64.b64decode("".join(values[0].split()), validate=True)
    if len(payload) != 2048 * 4:
        raise ValueError(f"{key}: unsupported FIR length {len(payload)} bytes")
    taps = struct.unpack("<2048f", payload)
    if not all(map(math.isfinite, taps)):
        raise ValueError(f"{key}: non-finite tap")
    return payload, taps


def inspect_nsx(path, member=None):
    result = []
    if path.is_dir():
        inputs = sorted(p for p in path.rglob("*.nsx") if p.is_file())
        samples = ((p.relative_to(path).as_posix(), p.read_bytes()) for p in inputs)
    elif path.suffix.casefold() == ".cab":
        listing = subprocess.run(["cabextract", "-l", str(path.resolve())],
                                 capture_output=True, text=True, check=True).stdout
        names = [entry.group(1) for line in listing.splitlines()
                 if (entry := re.fullmatch(r"\s*\d+\s*\|[^|]+\|\s*(.+\.nsx)", line, re.I))]
        if not names or len({name.casefold() for name in names}) != len(names):
            raise ValueError("CAB has no unique NSX members")
        if any(re.fullmatch(r"[A-Za-z0-9._ /-]+", name) is None for name in names):
            raise ValueError("Unsupported CAB member name")
        samples = ((name, subprocess.run(
            ["cabextract", "-p", "-F", name, str(path.resolve())],
            capture_output=True, check=True,
        ).stdout) for name in names if member is None or name == member)
    else:
        samples = [(path.name, path.read_bytes())]

    for name, raw in samples:
        if member is not None and name != member:
            continue
        sections = read_nsx(raw)
        settings = sections.get("Settings", {})
        firs = {}
        for key in FIR_KEYS:
            if key in settings:
                payload, taps = read_fir(settings.pop(key), key)
                firs[key] = {"tap_count": len(taps), "sha256": hashlib.sha256(payload).hexdigest()}
        result.append({"member": name, "sha256": hashlib.sha256(raw).hexdigest(),
                       "settings": settings, "identity": sections.get("Data", {}), "fir": firs})
    if not result:
        raise ValueError("No matching NSX files")
    return result


def read_eq(path):
    def unique_object(pairs):
        data = dict(pairs)
        if len(data) != len(pairs):
            raise ValueError("Duplicate UI EQ key")
        return data

    raw = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)
    keys = [key for key, _ in BANDS]
    if not isinstance(raw, dict) or set(raw) != set(keys):
        raise ValueError("Expected the ten Nahimic UI EQ slider keys (32 Hz through 16 kHz)")
    values = [raw[key] for key in keys]
    if any(type(gain) not in (int, float) or not -24 <= gain <= 24 for gain in values):
        raise ValueError("UI EQ gains must be numeric, finite and within ±24 dB")
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    inventory = actions.add_parser("inspect-nsx", help="Inspect an NSX, extracted directory, or CAB")
    inventory.add_argument("input", type=Path)
    inventory.add_argument("--member", help="Match one exact relative filename")
    hrtf = actions.add_parser("inspect-hrtf", help="Validate and describe the known LISTEN container")
    hrtf.add_argument("input", type=Path)
    eq = actions.add_parser("convert-eq", help="Convert a ten-band Nahimic UI JSON curve")
    eq.add_argument("input", type=Path)
    eq.add_argument("target", choices=("apo", "easyeffects"))
    eq.add_argument("--rate", type=int, choices=(44100, 48000, 96000), default=48000)
    fir = actions.add_parser("export-fir", help="Export the FIRs from one selected device NSX")
    fir.add_argument("input", type=Path)
    fir.add_argument("output", type=Path)
    fir.add_argument("--rate", type=int, choices=(44100, 48000, 96000), required=True,
                     help="Explicit source rate. The raw tap array does not specify it.")
    args = parser.parse_args()

    try:
        if args.action == "inspect-nsx":
            print(json.dumps(inspect_nsx(args.input, args.member), indent=2, ensure_ascii=False))
        elif args.action == "inspect-hrtf":
            raw = load(args.input)
            print(json.dumps({**global_header(raw), "directions": AZIMUTHS, "taps": EAR_TAPS,
                              "sha256": hashlib.sha256(raw).hexdigest()}, indent=2))
        elif args.action == "convert-eq":
            gains = read_eq(args.input)
            impulse = peaking_impulse(gains, args.rate)
            sample_peak = 20 * math.log10(float(abs(impulse).sum()))
            preamp = -(math.ceil(max(0, sample_peak) * 100) / 100 + 1)
            if args.target == "easyeffects":
                print(json.dumps(build_preset(gains, preamp), indent=2))
            else:
                print("# Nahimic UI slider gains as peaking approximations")
                print(f"Preamp: {preamp:.2f} dB")
                for (_, frequency), gain in zip(BANDS, gains, strict=True):
                    if gain:
                        print(f"Filter: ON PK Fc {frequency:g} Hz Gain {gain:g} dB Q {Q:g}")
        else:
            settings = read_nsx(args.input.read_bytes()).get("Settings", {})
            if not all(key in settings for key in FIR_KEYS):
                parser.error("Selected NSX has no supported stereo device correction FIR")
            _, left = read_fir(settings[FIR_KEYS[0]], FIR_KEYS[0])
            _, right = read_fir(settings[FIR_KEYS[1]], FIR_KEYS[1])
            write_wav(args.output, left, right, args.rate, exclusive=True)
    except (OSError, ValueError, ElementTree.ParseError) as error:
        parser.error(str(error))
    except subprocess.CalledProcessError as error:
        if isinstance(error.stderr, bytes):
            details = error.stderr.decode(errors="replace").strip()
        else:
            details = (error.stderr or "").strip()
        parser.error(details or str(error))


if __name__ == "__main__":
    main()
