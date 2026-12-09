#!/usr/bin/env python3
"""Convert known A-Volute LISTEN containers to NetCDF4 SimpleFreeFieldHRIR.

The source impulses include their propagation delay. The added SOFA delay is
zero. Export gives a horizontal direction table without selecting a playback
renderer or a headset calibration.
"""

import argparse
import os
import re
from pathlib import Path

import numpy as np
import sofar

from decode_hrtf import SAMPLE_RATE, load, records

ARCHIVE = Path(os.environ.get("NAHIMIC_ARCHIVE", Path(__file__).resolve().parent.parent))
SRC = ARCHIVE / "data" / "HRTF"
EE_IRS = Path(os.environ.get(
    "EASYEFFECTS_DATA", Path.home() / ".var/app/com.github.wwmm.easyeffects/data/easyeffects"
)) / "irs"


def read_hrirs(path):
    """Return positions and unmodified left/right taps for every direction."""
    directions = list(records(load(path)))
    positions = np.array([(azimuth, 0.0, 1.0) for azimuth, _, _ in directions])
    impulses = np.array([(left, right) for _, left, right in directions], dtype=np.float64)
    return positions, impulses


def write_sofa(path, positions, impulses, title):
    sofa = sofar.Sofa("SimpleFreeFieldHRIR", version="1.0")
    sofa.GLOBAL_Title = title
    sofa.GLOBAL_Origin = "A-Volute Nahimic assets, derived from IRCAM LISTEN"
    sofa.GLOBAL_DatabaseName = "IRCAM LISTEN"
    sofa.GLOBAL_License = "No redistribution permission asserted by this converter"
    sofa.SourcePosition = positions
    sofa.ReceiverPosition = np.array([[[0.0], [0.09], [0.0]], [[0.0], [-0.09], [0.0]]])
    sofa.Data_IR = impulses
    sofa.Data_SamplingRate = SAMPLE_RATE
    sofa.Data_Delay = np.zeros((1, 2))
    sofar.write_sofa(str(path), sofa, compression=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--subject", action="append", help="LISTEN subject number. May repeat.")
    parser.add_argument("--outdir", type=Path, default=EE_IRS)
    parser.add_argument("--no-average", action="store_true")
    args = parser.parse_args()

    files = {}
    for path in sorted(SRC.glob("Binaural_medium_LISTEN*_48000.hex")):
        match = re.fullmatch(r"Binaural_medium_LISTEN(\d+)_48000\.hex", path.name)
        if match:
            files[match[1]] = path
    subjects = list(dict.fromkeys(args.subject)) if args.subject else list(files)
    if not subjects or any(subject not in files for subject in subjects):
        parser.error(f"Unknown LISTEN subjects in {SRC}. Available: {', '.join(files) or 'none'}")

    args.outdir.mkdir(parents=True, exist_ok=True)
    loaded = []
    for subject in subjects:
        positions, impulses = read_hrirs(files[subject])
        loaded.append(impulses)
        output = args.outdir / f"Nahimic-HRTF-LISTEN{subject}.sofa"
        write_sofa(output, positions, impulses, f"Nahimic LISTEN {subject} horizontal HRIR")
        print(output)
    if not args.no_average:
        output = args.outdir / "Nahimic-HRTF-average.sofa"
        write_sofa(output, positions, np.mean(loaded, axis=0), "Mean Nahimic LISTEN horizontal HRIR")
        print(output)


if __name__ == "__main__":
    main()
