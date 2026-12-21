#!/usr/bin/env bash
cd "$(dirname "$0")"
[ -d .venv ] || { echo "Chua cai dat. Chay ./cai_dat.sh truoc."; exit 1; }
source .venv/bin/activate
python ke_san_alien_contra.py "$@"
