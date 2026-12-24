#!/bin/sh
set -eu
cd "${TDA_RUNTIME_DIR:-../work/local}"
echo 'b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897  model.gguf' | sha256sum -c -
exec ./llama-b13689/llama-server -m model.gguf -t 2 -c 6144 -np 1 --host 127.0.0.1 --port 18081 --no-webui --reasoning off
