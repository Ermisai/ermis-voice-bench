#!/bin/sh
# Runs on the Turin pod. Needs ERMIS_API_KEY in the environment (read from a 0600 file, never from argv).
# usage: ERMIS_API_KEY=<your Ermis API key> sh run_all.sh OUTDIR
OUT=${1:-out}; PY=${PY:-python3}; mkdir -p "$OUT"
# pro voice pinned: profile balanced + transcription_priority=accuracy (Pro voice always); latency = Flash voice
$PY demo_call2.py --scenario pizzaria --profile balanced --priority accuracy --out "$OUT/pizzaria-balanced"
$PY demo_call2.py --scenario segunda_via --profile balanced --priority accuracy --out "$OUT/segunda_via-balanced"
$PY demo_call2.py --scenario pizzaria_interrupcao --profile balanced --priority accuracy --out "$OUT/pizzaria-interrupcao"
$PY demo_call2.py --scenario pizzaria --profile latency --out "$OUT/pizzaria-latency"
$PY demo_call2.py --scenario segunda_via --profile latency --out "$OUT/segunda_via-latency"
