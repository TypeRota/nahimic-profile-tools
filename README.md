# Nahimic Profile Tools

Inspect known A-Volute/Nahimic configuration formats and convert explicitly selected audio data. The tools read local files without loading the Windows driver or changing playback settings.

| Input | What the tools can do |
| --- | --- |
| Driver CAB, extracted NSX directory, or a single NSX file | Inventory profiles, device IDs, effect switches, raw control values, and FIR hashes |
| Nahimic ten-band UI EQ JSON | Produce Equalizer APO or EasyEffects peaking-filter approximations |
| One device NSX containing two 2048-tap FIRs | Export a stereo IEEE float WAV or EasyEffects `.irs` with an explicitly supplied sample rate |
| Known 48 kHz LISTEN horizontal HRIR container | Inspect and export one or all 72 directions as WAV/IRS, or write SimpleFreeFieldHRIR SOFA |

The inventory preserves settings as saved. The installed driver's selection, overrides, signal order, and dynamic transfer curves require separate evidence. A stereo HRIR export describes one source direction. Multichannel binaural playback also needs source routing and a renderer.

## Install

Python 3.11 or later. Clone this repository and install into a virtual environment.

```sh
git clone https://github.com/TypeRota/nahimic-profile-tools.git
cd nahimic-profile-tools
python -m venv .venv
. .venv/bin/activate
python -m pip install .
```

On PowerShell, use `.\.venv\Scripts\Activate.ps1` in place of the shell activation command. If scripts are disabled, use `.\.venv\Scripts\python.exe -m pip install .` and invoke the installed programs directly in that directory.

CAB inspection also requires `cabextract` on PATH. Extracted NSX directories work without it. Install with `python -m pip install '.[sofa]'` to enable the SOFA exporter. Use `--help` on the installed commands for arguments and defaults.

## CLI examples

The paths below stand for your own files.

```sh
nahimic-profile inspect-nsx /path/to/driver.cab --member AudioProfiles/Gaming.nsx
nahimic-profile inspect-nsx /path/to/extracted/Cabinet
nahimic-profile convert-eq /path/to/curve.json apo --rate 48000 > fps.txt
nahimic-profile convert-eq /path/to/curve.json easyeffects --rate 48000 > fps.json
nahimic-profile export-fir /path/to/device.nsx device.irs --rate 48000
nahimic-profile inspect-hrtf /path/to/listen.hex

nahimic-hrtf info /path/to/listen.hex
nahimic-hrtf dump /path/to/listen.hex 90
nahimic-hrtf wav /path/to/listen.hex 90 direction.wav
nahimic-hrtf all /path/to/listen.hex wav-out
nahimic-hrir-irs --input-dir /path/to/listen-directory --all-azimuths --outdir irs-out
nahimic-hrir-sofa --input-dir /path/to/listen-directory --subject 1048 --no-average --outdir sofa-out
```

The EQ conversion uses the UI slider gains, Q 1.41 peaking filters, and an impulse-based sample peak budget. The generated curve is an approximation of the original UI EQ. The reported WAV rate for a device FIR comes from `--rate` because the float tap array has no rate field. Directory exporters expect filenames in the original `Binaural_medium_LISTEN####_48000.hex` form. The raw HRIRs already include arrival timing, so SOFA adds zero extra delay.

## Windows headphone example

The [Equalizer APO example](examples/equalizer-apo/README.md) has a reference, static EQ, a ReaComp-only comparison and a combined configuration. The standalone pure EQ can be tried before adding any VST. Compression may also reduce footsteps that coincide with a louder sound. The example includes setup, switching and rollback instructions.

## Tests

Install the SOFA extra. For the independent format tests, make FFmpeg, libmysofa, gcab, and cabextract available. The test suite generates its inputs and reads the output through independent libraries.

```sh
python -m pip install '.[sofa]'
NAHIMIC_REQUIRE_TEST_TOOLS=1 python -m unittest discover -s tests -v
```

CI builds and installs the wheel before running the tests on Python 3.11 and 3.13. It does not require vendor data. To reproduce the Equalizer APO render on Linux, supply local copies of the official [Equalizer APO 1.4.2 x64 installer](https://sourceforge.net/projects/equalizerapo/files/1.4.2/) and [ReaPlugs 2.36 x64 installer](https://www.reaper.fm/reaplugs/). The runner needs Wine, Xvfb, 7-Zip and NumPy and uses a temporary Wine prefix.

```sh
bash tools/benchmark_headphone_presets.sh EqualizerAPO-x64-1.4.2.exe reaplugs236_x64-install.exe results
python tools/compare_fps_dynamics.py > results/dynamics.json
```

The render checks 44.1, 48 and 96 kHz, including EQ response, compression slope, an overlap example and a bounded-input peak stress signal. The FFmpeg comparison uses synthetic source pairs to evaluate where frequency-selective processing helps. These are file-based tests. Windows device loading and listening remain separate checks.

## History and licenses

The Git history restores the surviving September tool snapshot and the two December fixes from local source copies. The restored commits have new IDs because the source files were extracted into this repository. Original historical commit objects that could not be recovered are outside this history.

The project code is [MIT licensed](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for dependencies, format references and example provenance.
