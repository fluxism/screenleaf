#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
dest="${SCREENLEAF_MODELS:-$HOME/.local/share/screenleaf/models}"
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
sha256sum -c - <<'CHECKSUMS'
da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0  text.json
afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1  text.onnx
f7f3b7af117d467b58374797691a6438d3e6b9e9cef800dfd5dced7f697a90cd  clip.json
73baab855d406190da9faa498cfedf65f15cf309f4cc7385b7b032e6d08e5c3a  clip.onnx
583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299  vision.onnx
CHECKSUMS
if [[ ! -d vosk-model-small-en-us-0.15 ]]; then
    curl -fLsS https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip -o voice.zip
    echo '30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498  voice.zip' | sha256sum -c -
    unzip -oq voice.zip
    rm voice.zip
fi
