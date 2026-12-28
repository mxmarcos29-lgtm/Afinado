#!/bin/sh
# Linux. Placa NVIDIA: ./instalar.sh nvidia
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
if [ "$1" = nvidia ]; then ort="onnxruntime-gpu[cuda,cudnn]"; else ort=onnxruntime; fi
.venv/bin/pip install -r requirements.txt "$ort"
echo "Pronto. Rode: .venv/bin/python -m cantoria_pc"
