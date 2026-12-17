#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p models
base="${HF_ENDPOINT:-https://huggingface.co}/Xenova/bge-small-zh-v1.5/resolve/75c43b069aac4d136ba6bc1122f995fedcfd2781"
for file in vocab.txt tokenizer.json tokenizer_config.json onnx/model_quantized.onnx; do
  dest="models/${file##*/}"
  curl -fsSL --retry 2 --connect-timeout 12 --max-time 240 "$base/$file" -o "$dest.part"
  hash=$(awk -v path="$dest" '$2==path {print $1}' scripts/model.sha256)
  printf '%s  %s\n' "$hash" "$dest.part" | shasum -a 256 -c -
  mv "$dest.part" "$dest"
done
shasum -a 256 -c scripts/model.sha256
