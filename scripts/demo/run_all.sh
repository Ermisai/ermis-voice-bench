#!/bin/sh
# Runs on the Turin pod. Needs ERMIS_API_KEY in the environment (read from a 0600 file, never from argv).
# usage: . ./plataforma.env; ERMIS_API_KEY="$STT_PRECISE_TOKEN" sh run_all.sh OUTDIR
OUT=${1:-out}; PY=${PY:-/config/bm/venv-api/bin/python}; mkdir -p "$OUT"
# pro voice pinned: profile balanced + transcription_priority=accuracy (k24 always); latency = Flash voice (k6)
$PY demo_call2.py --scenario pizzaria --profile balanced --priority accuracy --out "$OUT/pizzaria-balanced"
$PY demo_call2.py --scenario segunda_via --profile balanced --priority accuracy --out "$OUT/segunda_via-balanced"
$PY demo_call2.py --scenario pizzaria_interrupcao --profile balanced --priority accuracy --out "$OUT/pizzaria-interrupcao"
$PY demo_call2.py --scenario pizzaria --profile latency --out "$OUT/pizzaria-latency"
$PY demo_call2.py --scenario segunda_via --profile latency --out "$OUT/segunda_via-latency"
