#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
dest="${RECALL_MODELS:-$HOME/.local/share/recall3/models}"
mkdir -p "$dest"
fetch() {
  [[ -f "$dest/$2" ]] && return
  curl --fail --retry 2 -L "https://huggingface.co/Xenova/$1" -o "$dest/$2.tmp"
  mv "$dest/$2.tmp" "$dest/$2"
}
text=all-MiniLM-L6-v2/resolve/751bff37182d3f1213fa05d7196b954e230abad9
clip=clip-vit-base-patch32/resolve/6b7c523703ae26e39be4b03774966f8571c7f523
fetch "$text/tokenizer.json" text.json
fetch "$text/onnx/model_quantized.onnx" text.onnx
fetch "$clip/tokenizer.json" clip.json
fetch "$clip/onnx/text_model_quantized.onnx" clip.onnx
fetch "$clip/onnx/vision_model_quantized.onnx" vision.onnx
cd "$dest"
sha256sum text.* clip.* vision.onnx
