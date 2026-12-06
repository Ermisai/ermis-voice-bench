"""Sanitize raw call logs and export Hugging Face dataset (data/*.jsonl + audio/*/*.mp3)."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path


def sanitize_transcript(raw_text: str) -> str:
    """Keep only [timestamp] AGENT / CALLER dialogue lines; strip internal headers & engine tags."""
    clean_lines: list[str] = []
    for line in raw_text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if re.match(r"^\[\s*\d+\.\d+\]\s+(AGENTE\*?|AGENT\*?|CLIENTE|CALLER)\b", s):
            # Strip trailing internal annotation like "(dito pelo motor: ...)"
            s = re.sub(r"\s*\(dito pelo motor:.*\)$", "", s)
            clean_lines.append(s)
    return "\n".join(clean_lines)


def export_split(src_dir: Path, audio_out: Path, rel_audio_prefix: str, lang: str) -> list[dict]:
    audio_out.mkdir(parents=True, exist_ok=True)
    records: list[dict] = []
    for call_dir in sorted(src_dir.iterdir()):
        if not call_dir.is_dir():
            continue
        av_path = call_dir / "avaliacao.json"
        wav_path = call_dir / "ligacao_mix.wav"
        txt_path = call_dir / "conversa.txt"
        if not (av_path.exists() and wav_path.exists()):
            continue
        av = json.loads(av_path.read_text())
        cid = av.get("id", call_dir.name)
        mp3_name = f"{cid}.mp3"
        mp3_path = audio_out / mp3_name
        if not mp3_path.exists():
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav_path), "-ac", "2", "-b:a", "64k", str(mp3_path)],
                check=True,
            )
        transcript = sanitize_transcript(txt_path.read_text()) if txt_path.exists() else ""
        records.append({
            "id": cid,
            "language": lang,
            "agent": av.get("agente", cid.split("__")[0]),
            "persona": av.get("persona", cid.split("__")[1] if "__" in cid else "unknown"),
            "channel": av.get("nivel", cid.split("__")[-1] if "__" in cid else "telefone"),
            "duration_s": round(float(av.get("duracao_s", 0.0)), 2),
            "task_completed": bool(av.get("fim_certo", False)),
            "unheard_turns": int(av.get("no_reply", 0)),
            "false_barge_in": int(av.get("falsos_barge", 0)),
            "audio": f"{rel_audio_prefix}/{mp3_name}",
            "transcript": transcript,
        })
    return records


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pt-dir", type=Path, required=True)
    ap.add_argument("--en-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()

    data_dir = args.out_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    pt_rows = export_split(args.pt_dir, args.out_dir / "audio/pt_br", "audio/pt_br", "pt-BR")
    en_rows = export_split(args.en_dir, args.out_dir / "audio/en_us", "audio/en_us", "en-US")

    (data_dir / "pt_br.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in pt_rows) + "\n")
    (data_dir / "en_us.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in en_rows) + "\n")
    print(f"Exported pt_br={len(pt_rows)} en_us={len(en_rows)}")


if __name__ == "__main__":
    main()
