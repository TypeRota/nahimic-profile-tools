#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 3 ]]; then
    printf 'Usage: bash %s EqualizerAPO-x64-1.4.2.exe reaplugs236_x64-install.exe results-directory\n' "$0" >&2
    exit 2
fi

tools_dir=$(cd -- "$(dirname -- "$0")" && pwd)
apo_installer=$(realpath -- "$1")
reacomp_installer=$(realpath -- "$2")
mkdir -p -- "$3"
results=$(mktemp -d -- "$(realpath -- "$3")/nahimic-apex.XXXXXXXX")
lab=$(mktemp -d /tmp/nahimic-apex-benchmark.XXXXXXXX)
export WINEPREFIX="$lab/wine-prefix"
export WINEDEBUG=-all LIBGL_ALWAYS_SOFTWARE=1 PYTHONDONTWRITEBYTECODE=1
trap 'wineserver -k 2>/dev/null || true; rm -rf -- "$lab"' EXIT

7z x -y "-o$lab/apo" "$apo_installer" Benchmark.exe fftw3f.dll sndfile.dll \
    msvcp140.dll msvcp140_1.dll vcruntime140.dll vcruntime140_1.dll > "$results/apo-extract.log"
7z x -y "-o$lab/apo/VSTPlugins" "$reacomp_installer" reacomp-standalone.dll > "$results/reacomp-extract.log"
test -f "$lab/apo/Benchmark.exe"
test -f "$lab/apo/VSTPlugins/reacomp-standalone.dll"
mkdir -p -- "$lab/config" "$lab/render"
cp -a -- "$tools_dir/../examples/equalizer-apo/miprota-apex" "$lab/config/"

for rate in 44100 48000 96000; do
    python3 "$tools_dir/validate_headphone_presets.py" generate "$lab/render/$rate" --rate "$rate"
done

benchmark_status=0
xvfb-run -a bash -s -- "$lab" > "$results/wine.log" 2>&1 <<'BENCHMARK' || benchmark_status=$?
set -euo pipefail
cd -- "$1"
wine reg add 'HKLM\SOFTWARE\EqualizerAPO' /v InstallPath /t REG_SZ /d "$(winepath -w "$1/apo")" /f
wine reg add 'HKLM\SOFTWARE\EqualizerAPO' /v ConfigPath /t REG_SZ /d "$(winepath -w "$1/config")" /f
for rate in 44100 48000 96000; do
    output="$1/render/$rate"
    for config in config/miprota-apex/0*.txt; do
        name=${config##*/}
        printf 'Include: miprota-apex/%s\n' "$name" > config/config.txt
        wine apo/Benchmark.exe --nopause --verbose --batchsize 256 \
            -i "$(winepath -w "$output/stimulus.wav")" \
            -o "$(winepath -w "$output/${name%.txt}.wav")" \
            > "$output/${name%.txt}.log" 2>&1
    done
done
BENCHMARK

cp -a -- "$lab/render/." "$results/"
if (( benchmark_status != 0 )); then
    printf 'Benchmark failed. Logs in %s\n' "$results" >&2
    exit "$benchmark_status"
fi

for rate in 44100 48000 96000; do
    python3 "$tools_dir/validate_headphone_presets.py" check "$results/$rate" --rate "$rate" \
        > "$results/$rate/results.json"
done
printf 'Validated 44.1, 48 and 96 kHz. Results in %s\n' "$results"
