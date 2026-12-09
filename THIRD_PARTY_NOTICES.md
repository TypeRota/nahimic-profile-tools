# Third-party notices

This repository contains tooling and synthetic tests. Nahimic and A-Volute are names of their respective owners. Third-party drivers, programs, libraries, firmware and recorded HRTF data are distributed by their respective projects or rights holders.

- The example EQ uses the documented ten slider gains from the FPS Competition preset in the linked Lenovo sample. The example's peaking filters, gain budget and compressor design are documented approximations. [Sample repository commit](https://github.com/QuantumDev-CERN/Reverse_Engineering_Nahimic/tree/e956c88f2ab7d19669748a99db23019e1356f27f)
- The EQ implementation uses the published peaking filter formulas. [Audio EQ Cookbook](https://www.w3.org/TR/audio-eq-cookbook/)
- HRIR inputs identified as LISTEN originate from IRCAM measurement data in an A-Volute container. The utilities preserve supplied samples and are not a license grant for source data or converted output. [IRCAM LISTEN database](https://sofacoustics.org/data/database/listen%20%28hrtf%29/) · [SOFA specification](https://sofacoustics.org/mediawiki/index.php/SimpleFreeFieldHRIR)
- NumPy and the optional sofar/NetCDF packages are separate dependencies. FFmpeg, libmysofa, gcab, cabextract, Wine, Equalizer APO and Cockos ReaPlugs are used separately for interoperability or optional validation. Their own licensing terms apply. ReaComp itself is supplied by Cockos.
