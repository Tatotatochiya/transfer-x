#!/usr/bin/env bash
# Makes the demo video from nothing: starts a throwaway copy of the app, speaks
# the script, films the transfer on three devices and puts it all together in
# out/transferex-demo.mp4. Needs only Docker; about 10 minutes.
#
#   scripts/demo-video/render.sh          everything
#   scripts/demo-video/render.sh cut      keep the last filming; redo voice, captions and edit
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p .cache out

fetch() { # name, sha256
  [ -f ".cache/$1" ] || curl -fL --progress-bar -o ".cache/$1.part" "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/$1"
  [ -f ".cache/$1" ] || mv ".cache/$1.part" ".cache/$1"
  echo "$2  .cache/$1" | sha256sum --check --quiet
}
fetch kokoro-v1.0.onnx 7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5
fetch voices-v1.0.bin bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d

tool() { ./stack.sh run --rm --user "$(id -u):$(id -g)" "$@"; }
trap './stack.sh down' EXIT

./stack.sh up
tool studio python voice.py
[ "${1:-}" = cut ] || tool recorder node record.mjs
tool recorder node stills.mjs
tool studio python compose.py
echo "Done: $PWD/out/transferex-demo.mp4"
