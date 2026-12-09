#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Export individual A-Volute directions as stereo float WAV (.irs).

Left and right kernels correspond to one source direction. A stereo kernel
represents that fixed direction.
"""

import argparse
import glob
import os
import re
import sys

import numpy as np
from decode_hrtf import AZIMUTH_STEP, load, records, write_wav as write_irs

HERE = os.path.dirname(os.path.abspath(__file__))
ARCHIVE = os.environ.get("NAHIMIC_ARCHIVE", os.path.dirname(HERE))
SRC = os.path.join(ARCHIVE, "data", "HRTF")
EE_IRS = os.path.join(os.environ.get("EASYEFFECTS_DATA", os.path.expanduser(
    "~/.var/app/com.github.wwmm.easyeffects/data/easyeffects")), "irs")


def read_all(path):
    """Return ir[M, 2, N] float32 for one .hex file."""
    return np.asarray([(left, right) for _, left, right in records(load(path))],
                      dtype=np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--azimuth", type=int, default=0,
                    help="方位角，0=正前 90=左 180=后 270=右（默认 0）")
    ap.add_argument("--all-azimuths", action="store_true",
                    help="导出全部 72 个方位（每个受试者 72 个文件）")
    ap.add_argument("--input-dir", default=SRC, help="Directory of LISTEN hex assets")
    ap.add_argument("--outdir", default=EE_IRS)
    args = ap.parse_args()
    if not args.all_azimuths and args.azimuth % AZIMUTH_STEP:
        ap.error(f"azimuth must be a multiple of {AZIMUTH_STEP} degrees")

    files = sorted(glob.glob(os.path.join(args.input_dir, "Binaural_medium_LISTEN*_48000.hex")))
    if not files:
        ap.error(f"No LISTEN hex files found in {args.input_dir}")
    os.makedirs(args.outdir, exist_ok=True)

    print("%-34s %s" % ("输出文件", "来源"))
    print("-" * 72)
    written = 0
    avg = None

    for path in files:
        m = re.search(r"LISTEN(\d+)", os.path.basename(path))
        if not m:
            continue
        subject = m.group(1)
        ir = read_all(path)
        avg = ir if avg is None else avg + ir

        if args.all_azimuths:
            for k in range(ir.shape[0]):
                name = "Nahimic-HRTF-L%s-az%03d" % (subject, k * AZIMUTH_STEP)
                write_irs(os.path.join(args.outdir, name + ".irs"),
                          ir[k, 0], ir[k, 1], exclusive=True)
                written += 1
            print("%-34s 全部 72 个方位" % ("Nahimic-HRTF-L%s-az***" % subject))
        else:
            k = (args.azimuth % 360) // AZIMUTH_STEP
            name = "Nahimic-HRTF-L%s-az%03d" % (subject, k * AZIMUTH_STEP)
            write_irs(os.path.join(args.outdir, name + ".irs"),
                      ir[k, 0], ir[k, 1], exclusive=True)
            written += 1
            print("%-34s LISTEN %s @ %d°" % (name, subject, k * AZIMUTH_STEP))

    if avg is not None and not args.all_azimuths:
        avg = avg / len(files)
        k = (args.azimuth % 360) // AZIMUTH_STEP
        name = "Nahimic-HRTF-average-az%03d" % (k * AZIMUTH_STEP)
        write_irs(os.path.join(args.outdir, name + ".irs"), avg[k, 0], avg[k, 1], exclusive=True)
        written += 1
        print("%-34s %d 受试者平均" % (name, len(files)))

    print("\n写出 %d 个 .irs → %s" % (written, args.outdir))
    if not args.all_azimuths:
        print("\n在 EasyEffects 卷积器里把 Kernel 选成上面任一名字即可。")


if __name__ == "__main__":
    main()
