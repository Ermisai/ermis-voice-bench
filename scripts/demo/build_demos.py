"""Turns the recorded calls (NAME.wav + NAME.json from demo_call2.py) into the site files: NAME.mp3 (mono 16 kHz,
48 kbps, caller and agent mixed, like the 27/11 demos) and demos.json (segments + waveform peaks per channel).

    python3 build_demos.py RECORDED_DIR SITE_DEMO_DIR
"""
import array, json, subprocess, sys, wave
from pathlib import Path

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
BIN = 0.04
META = {  # extra, human-readable fields per demo
    "pizzaria-interrupcao": "Barge-in: the caller corrects the order while the agent reads it back.",
}
out = {}
for wav in sorted(src.glob("*.wav")):
    name = wav.stem
    meta = json.loads((src / f"{name}.json").read_text())
    with wave.open(str(wav)) as w:
        a = array.array("h"); a.frombytes(w.readframes(w.getnframes())); rate = w.getframerate()
    n = rate * 2 and int(BIN * rate)
    peaks = {}
    for ch, label in ((0, "caller"), (1, "agent")):
        x = a[ch::2]
        peaks[label] = [round(max((abs(v) for v in x[i:i + n]), default=0) / 32768, 3) for i in range(0, len(x), n)]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-ac", "1", "-ar", "16000", "-b:a", "48k",
                    str(dst / f"{name}.mp3")], check=True)
    segs = []
    for s in meta["segments"]:
        s = dict(s)
        if s["channel"] == "agent":
            s["decide"] = s.get("decide")  # None for the greeting
        segs.append(s)
    entry = {"scenario": meta["scenario"], "profile": meta["profile"], "agent_voice": meta["agent_voice"],
             "duration_s": meta["duration_s"], "segments": segs, "bin_s": BIN, "peaks": peaks}
    for k in ("tts", "priority", "note"):
        if k in meta:
            entry[k] = meta[k]
    if name in META:
        entry.setdefault("note", META[name])
    out[name] = entry
(dst / "demos.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
print(list(out))
