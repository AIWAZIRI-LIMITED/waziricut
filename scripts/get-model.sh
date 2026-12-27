#!/usr/bin/env bash
# Downloads the English speech model (about 480 MB). NVIDIA Parakeet TDT 0.6B v2, CC-BY-4.0.
set -euo pipefail
name=sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8
dest="$HOME/.cache/waziricut"
mkdir -p "$dest"
[ -f "$dest/$name/tokens.txt" ] && { echo "Model already present."; exit 0; }
curl --fail -L "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/$name.tar.bz2" | tar xjf - -C "$dest"
echo "Model installed in $dest/$name"
