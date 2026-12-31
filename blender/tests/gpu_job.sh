#!/bin/bash
# Runs check_gpu.py on a bare cloud machine with an NVIDIA card (image python:3.13). $1: branch, rest: check_gpu arguments.
apt-get update -qq >/dev/null 2>&1
apt-get install -y -qq libgl1 libegl1 libxi6 libxxf86vm1 libxfixes3 libxrender1 libxkbcommon0 libsm6 libice6 libvulkan1 >/dev/null 2>&1
pip install -q bpy==5.3.1 pillow --extra-index-url https://download.blender.org/pypi/ 2>&1 | grep -i error
python -u /w/blender/tests/check_gpu.py -- "$@" 2>&1 | grep --line-buffered -E 'first|empty|bright|Error|error|No |line '
cd "$2" && python - <<'P'
import base64, glob, io
from PIL import Image
files = sorted(f for f in glob.glob("*_*.png"))
sheet = Image.new("RGB", (200 * max(1, (len(files) + 1) // 2), 400))
for i, f in enumerate(files):
    sheet.paste(Image.open(f).convert("RGB").resize((200, 200)), (200 * (i // 2), 200 * (i % 2)))
out = io.BytesIO(); sheet.save(out, "JPEG", quality=70)
text = base64.b64encode(out.getvalue()).decode()
for i in range(0, len(text), 3000): print("IMG", text[i:i + 3000])
P
echo DONE
