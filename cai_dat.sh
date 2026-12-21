#!/usr/bin/env bash
cd "$(dirname "$0")"
PY=$(command -v python3.11 || command -v python3.10 || command -v python3)
$PY -m venv .venv && source .venv/bin/activate
pip install --upgrade pip && pip install -r requirements.txt
echo "Cai dat xong. Chay: ./chay_game.sh"
