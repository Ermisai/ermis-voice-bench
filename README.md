# Ermis Voice Bench (`ermis-voice-bench`)

[![arXiv](https://img.shields.io/badge/arXiv-2612.12906-b31b1b?logo=arxiv)](https://arxiv.org/abs/2612.12906)
[![Demo](https://img.shields.io/badge/Demo-GitHub%20Pages-blue?logo=github)](https://ermisai.github.io/ermis-voice-bench/)
[![Dataset](https://img.shields.io/badge/%F0%9F%A4%97%20Dataset-ermis--voice--bench-yellow)](https://huggingface.co/datasets/ermis-ai/ermis-voice-bench)
[![License](https://img.shields.io/badge/code-Apache--2.0-green)](LICENSE)
[![Data license](https://img.shields.io/badge/data-CC%20BY%204.0-lightgrey)](DATASET_LICENSE)

Public evaluation protocol, 8 kHz telephony channel simulator, statistical scripts and a customer-sentiment dataset accompanying the **Ermis Voice Technical Report** (*Ermis Voice: Listening and Turn-Boundary Control for CPU-Based Telephone Voice Agents*, December 2026).

- **Code & Protocol License:** Apache-2.0 (`LICENSE`)
- **Dataset License:** CC-BY-4.0 (`DATASET_LICENSE`)
- **Evaluation audio (Hugging Face):** `https://huggingface.co/datasets/ermis-ai/ermis-voice-bench` (184 simulated calls, 8 kHz MP3 + JSONL, CC BY 4.0)
- **GitHub Repository:** `https://github.com/Ermisai/ermis-voice-bench`

---

## Overview / Visão Geral

`ermis-voice-bench` evaluates real-time telephony voice agents strictly as **black-box systems** over 8 kHz $\mu$-law audio in 20 ms frames across four multi-turn customer-service scenarios:

1. **`segunda_via` (Billing Copy):** service identification, date of birth, and dictated email confirmation/repair.
2. **`ura` (Telecom IVR Routing):** intent routing (billing, technical outage, sales) and account number capture.
3. **`pizzaria` (Food Ordering):** multi-item pizza order, flavor selection, and street address confirmation.
4. **`agendamento` (Clinic Scheduling):** patient name, DDD phone number capture, and appointment confirmation.

### Caller Personas & Telephone Channel
- **Personas:** `protocol/personas.py` (15 PT-BR personas) and `protocol/personas_en.py` (15 EN personas; 8 of them in the reported English battery) — cooperative, hesitant (stitched acoustic pauses of 250–1200 ms), monosyllabic, interrupting, elderly, dictating digits/emails, noisy environment, changing mind mid-call, and speaking all at once.
- **Physical Telephone Channel (`protocol/canal.py`):** 300–3400 Hz bandpass filtering, 8 kHz $\mu$-law quantization, stationary noise, overlapping background babble, bursty packet loss, and acoustic echo across three levels (set to approximate telephone-call WER; the calibration was not verified):
  - `telefone` (28–35 dB SNR)
  - `ruidoso` (18–22 dB SNR + background speech)
  - `ruim` (12–15 dB SNR + loud background speech, drop-outs, echo)

## Repository Layout

| Path | Description |
|---|---|
| `protocol/canal.py` | Physical 8 kHz $\mu$-law telephone channel simulator (`telefone`, `ruidoso`, `ruim`) |
| `protocol/cenarios.py` | PT-BR multi-turn scenarios & deterministic slot/completion rules |
| `protocol/personas.py` | PT-BR caller personas and acoustic hesitation stitching |
| `protocol/personas_en.py` | EN caller personas |
| `protocol/analise_rigor.py` | Exact McNemar test, Fisher exact test, and 95% Wilson CI calculator |
| `protocol/eot_ulaw_runner.py` | Real-time 8 kHz $\mu$-law `eot-bench` runner over the public Ermis Voice SDK/API |
| `scripts/build_hf_dataset.py` | Exports battery calls (8 kHz MP3 + JSONL metadata) for the audio release on Hugging Face |
| `datasets/sentimento-ptbr/` | 415 synthetic PT-BR customer utterances with human and Ermis sentiment labels (CC BY 4.0) |
| `site/` | Project page (GitHub Pages): report PDFs (EN and PT) and figures |

## What is and is not included

Included:
- the evaluation protocol as code: personas, scenarios and success criteria, the telephone channel simulator, the
  `eot-bench` runner and the statistics;
- `datasets/sentimento-ptbr/`: 415 synthetic or hand-written utterances with labels (no real customer data);
- the technical report (English and Portuguese PDFs) and its figures, under `site/`;
- on Hugging Face, the evaluation audio: 92 pt-BR and 92 en-US simulated calls (8 kHz MP3) with per-call metadata.
  All caller and agent voices are synthetic Ermis voices.

Not included:
- **Private sets.** The CallCenter (telephone calls) and WPP (voice messages) sets used in the report are private,
  reported only as aggregates, and are not distributed. No calls from Ermis Voice customers were used.
- **Third-party benchmarks.** `eot-bench`, Full-Duplex-Bench v1.0/v3 and TurnBench audio, and any 8 kHz version of it,
  are not redistributed; get them from their authors under their own licences.
- **The battery harness.** The protocol files import a caller-side harness (`cliente`, `voz`, `ditado/normaliza`:
  the dialogue loop of the simulated caller and its speech synthesis) that is not part of this release, so the
  batteries are documented here but do not run end to end from this repository alone. `analise_rigor.py`,
  `canal.py` (with your own speech input), `eot_ulaw_runner.py` (with an Ermis Voice API key) and
  `datasets/sentimento-ptbr/metricas.py` run on their own.
- **The Ermis Voice engine.** The evaluated system is a commercial API, tested as a black box through its public SDK.

## Reproducing Statistical Analysis

```bash
python3 protocol/analise_rigor.py --varre-dir /path/to/paired_runs --baseline Xbase
python3 datasets/sentimento-ptbr/metricas.py
```

## Licenses

- Code and protocol: Apache-2.0 (`LICENSE`).
- Data (`datasets/`) and the report figures: CC BY 4.0 (`DATASET_LICENSE`).

## Citation

```bibtex
@techreport{ermisvoice2026,
  title       = {Ermis Voice: Listening and Turn-Boundary Control for CPU-Based Telephone Voice Agents},
  author      = {{Ermis Research}},
  institution = {Ermis},
  year        = {2026},
  month       = {dec},
  url         = {https://github.com/Ermisai/ermis-voice-bench}
}
```
