"""Records a scripted demo call against the Voice API, both channels, for the public showcase.

The caller is a scripted voice (synthesized once with POST /v1/tts/predict, then sent as real-time 8 kHz mu-law); the
agent is the Voice API with Ermis Decide (``custom_intents``): the customer's script answers each turn as soon as the
``decision`` arrives, with no LLM. Output: a stereo WAV (left = caller, right = agent, both 8 kHz, on the same
timeline) and a JSON with each segment (channel, start, end, text, intent, response latency).

    ERMIS_API_KEY=... python demo_call.py --scenario pizzaria --profile latency --out out/pizzaria-latency
"""

from __future__ import annotations

import argparse
import array
import asyncio
import json
import os
import time
import wave
from pathlib import Path

import httpx
from websockets.asyncio.client import connect

SCENARIOS = {
    "pizzaria": {
        "agent_voice": "Clara",
        "caller_voice": "Bruno",
        "custom_intents": [
            {"key": "pedir_pizza", "label": "Pedir pizza", "description": "quer pedir pizza, tamanho"},
            {"key": "escolher_sabor", "label": "Escolher sabor", "description": "diz o sabor ou meio a meio"},
            {"key": "informar_endereco", "label": "Informar endereço", "description": "rua, número, complemento"},
            {"key": "corrigir_pedido", "label": "Corrigir pedido", "description": "troca o sabor, o tamanho ou outro item do pedido"},
            {"key": "confirmar_pedido", "label": "Confirmar pedido", "description": "confirma que o pedido está certo"},
        ],
        "vocabulary": ["pizza", "calabresa", "quatro queijos", "margherita"],
        "greeting": "Oi! Pizzaria Bella Napoli, aqui é a Clara. O que vai ser hoje?",
        # (caller text, agent reply, slots to read from that caller turn, barge_at)
        # slots: (kind, name, type, description); kind "expect" is sent before the caller speaks, "extract" after the transcript
        "turns": [
            {"c": "Oi, boa noite! Eu queria pedir uma pizza grande.", "a": "Claro! De qual sabor vai ser?",
             "slots": [("extract", "tamanho", "text", "tamanho da pizza (pequena, média, grande)")]},
            {"c": "Hum... meio a meio. Metade calabresa e metade quatro queijos.",
             "a": "Anotado: grande, meio calabresa e meio quatro queijos. Vai querer alguma bebida?",
             "slots": [("extract", "sabor", "text", "sabor ou sabores da pizza")]},
            {"c": "Não, só isso.", "a": "Perfeito. Qual é o endereço de entrega?", "slots": []},
            {"c": "Rua das Flores, cento e vinte, apartamento trinta e dois.",
             "a": "Rua das Flores, cento e vinte, apartamento trinta e dois. Chega em uns quarenta minutos!",
             "slots": [("extract", "endereco", "address", "rua, número e complemento")]},
            {"c": "Ótimo, obrigado. Boa noite!", "a": "Eu que agradeço! Boa noite e bom apetite.", "slots": []},
        ],
    },
    "pizzaria_interrupcao": {
        "agent_voice": "Clara",
        "caller_voice": "Bruno",
        "custom_intents": [
            {"key": "pedir_pizza", "label": "Pedir pizza", "description": "quer pedir pizza, tamanho e sabor"},
            {"key": "informar_endereco", "label": "Informar endereço", "description": "rua, número, complemento"},
            {"key": "corrigir_pedido", "label": "Corrigir pedido", "description": "troca o sabor, o tamanho ou outro item do pedido"},
            {"key": "confirmar_pedido", "label": "Confirmar pedido", "description": "confirma que o pedido está certo"},
        ],
        "vocabulary": ["pizza", "calabresa", "quatro queijos", "margherita"],
        "greeting": "Oi! Pizzaria Bella Napoli, aqui é a Clara. O que vai ser hoje?",
        "turns": [
            {"c": "Oi, boa noite! Quero uma pizza grande de calabresa.",
             "a": "Anotado: uma pizza grande de calabresa. Qual é o endereço de entrega?",
             "slots": [("extract", "tamanho", "text", "tamanho da pizza"), ("extract", "sabor", "text", "sabor da pizza")]},
            {"c": "Rua das Flores, cento e vinte, apartamento trinta e dois.",
             "a": "Então vou confirmar o seu pedido: uma pizza grande de calabresa, para entregar na Rua das Flores, cento e vinte, apartamento trinta e dois, com pagamento na entrega e previsão de quarenta minutos. Está tudo certo?",
             "slots": [("extract", "endereco", "address", "rua, número e complemento")]},
            {"c": "Peraí, na verdade é de quatro queijos, não de calabresa.",
             "a": "Sem problema! Troquei para uma pizza grande de quatro queijos. O endereço continua o mesmo. Posso confirmar?",
             "slots": [("extract", "sabor", "text", "novo sabor da pizza")], "barge_at": 5.5},
            {"c": "Pode sim, obrigado!", "a": "Pedido confirmado! Chega em uns quarenta minutos. Boa noite!", "slots": []},
        ],
    },
    "segunda_via": {
        "agent_voice": "Hugo",
        "caller_voice": "Fernanda",
        "custom_intents": [
            {"key": "segunda_via", "label": "Segunda via", "description": "boleto, fatura ou conta"},
            {"key": "informar_dado", "label": "Informar dado", "description": "CPF, data, e-mail"},
        ],
        "greeting": "Oi! Central de atendimento da Conecta Fibra, aqui é o Hugo. Como posso ajudar?",
        "turns": [
            {"c": "Oi, tudo bem? Eu preciso da segunda via do meu boleto.",
             "a": "Claro! Pra localizar o cadastro, qual é o seu CPF?", "slots": []},
            {"c": "É um dois três, quatro cinco seis, sete oito nove, zero zero.",
             "a": "Obrigado. Encontrei aqui. Pra qual e-mail eu mando o boleto?",
             "slots": [("extract", "cpf", "cpf", "CPF do cliente")]},
            {"c": "Pode mandar pra fernanda ponto lima arroba gmail ponto com.",
             "a": "Pronto, enviei a segunda via para fernanda ponto lima arroba gmail ponto com. Vence no dia dez.",
             "slots": [("extract", "email", "email", "e-mail do cliente")]},
            {"c": "Perfeito, era só isso. Obrigada!", "a": "Por nada! Tenha um ótimo dia.", "slots": []},
        ],
    },
}

SIZES = ["pequena", "média", "media", "grande", "gigante", "família"]
FLAVOURS = ["calabresa", "quatro queijos", "margherita", "portuguesa", "frango"]


def script_slot(name: str, text: str):
    """The customer's own script reading size and flavour from the transcript (Ermis returns the whole sentence for
    free-text slots): list of the words found, in the order said."""
    low = text.lower().split(" não ")[0]  # "é de quatro queijos, não de calabresa": what comes after "não" is dropped
    words = SIZES if name == "tamanho" else FLAVOURS
    found = [w for _, w in sorted((low.find(w), w) for w in words if w in low)]
    return found[0] if len(found) == 1 else (found or None)


FRAME = 160  # 20 ms of 8 kHz mu-law


def _lin2ulaw(s: int) -> int:
    bias, clip = 0x84, 32635
    sign = 0x80 if s < 0 else 0
    s = min(clip, -s if s < 0 else s) + bias
    exp = 7
    for e in range(7, -1, -1):
        if s & (0x4000 >> (7 - e)):
            exp = e
            break
    mant = (s >> (exp + 3)) & 0x0F
    return ~(sign | (exp << 4) | mant) & 0xFF


def _ulaw2lin(u: int) -> int:
    u = ~u & 0xFF
    sign, exp, mant = u & 0x80, (u >> 4) & 0x07, u & 0x0F
    s = (((mant << 3) + 0x84) << exp) - 0x84
    return -s if sign else s


ULAW2LIN = [_ulaw2lin(i) for i in range(256)]


def pcm48_to_ulaw8(pcm: bytes) -> bytes:
    """PCM16 48 kHz -> mu-law 8 kHz (average of 6 samples as a crude low-pass, enough for a phone line)."""
    a = array.array("h")
    a.frombytes(pcm[: len(pcm) // 2 * 2])
    out = bytearray()
    for i in range(0, len(a) - 5, 6):
        out.append(_lin2ulaw(sum(a[i : i + 6]) // 6))
    return bytes(out)


async def synth_caller(http: httpx.AsyncClient, auth: dict, text: str, voice: str) -> bytes:
    resp = await http.post("/v1/tts/predict", json={"text": text, "voice": voice}, headers=auth, timeout=60)
    resp.raise_for_status()
    pcm = resp.content
    if pcm[:4] == b"RIFF":  # WAV: skip the header
        pcm = pcm[44:]
    silence = b"\xff" * 1200  # 150 ms of breath before the caller speaks
    return silence + pcm48_to_ulaw8(pcm)


async def run(args) -> None:
    sc = SCENARIOS[args.scenario]
    turns = sc["turns"]
    key = os.environ["ERMIS_API_KEY"]
    auth = {"Authorization": f"Bearer {key}"}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    voice = args.voice or sc["agent_voice"]
    async with httpx.AsyncClient(base_url=args.api, timeout=30) as http:
        caller_audio = [await synth_caller(http, auth, t["c"], sc["caller_voice"]) for t in turns]
        body = {
            "transport": "websocket",
            "profile": args.profile,
            "voice": voice,
            "custom_intents": sc["custom_intents"],
            "vocabulary": sc.get("vocabulary", []),
        }
        if args.priority:
            body["transcription_priority"] = args.priority
        resp = await http.post("/v1/voice/sessions", json=body, headers=auth)
        resp.raise_for_status()
        session = resp.json()

    t0 = time.monotonic()
    caller_track = bytearray()
    agent_chunks: list[list] = []  # [start time, mu-law]
    segments: list[dict] = []
    events: list[dict] = []
    slots_by_id: dict[str, dict] = {}
    play_end = 0.0
    item = {"id": None, "first": None, "bytes": 0}
    talk: list[bytes] = []
    speech_done: asyncio.Future | None = None
    played: dict[str, asyncio.Event] = {}
    first_audio: dict[str, asyncio.Event] = {}
    ended = asyncio.Event()
    turn_state = {"k": -1, "caller_end": None, "decision": None, "decision_full": None}

    async with connect(session["control_url"], additional_headers=auth, max_size=None) as ws:

        async def send(msg: dict) -> None:
            await ws.send(json.dumps(msg))

        async def sender() -> None:
            nonlocal speech_done
            loop = asyncio.get_running_loop()
            start, n = loop.time(), 0
            while not ended.is_set():
                if talk:
                    frame = talk.pop(0)
                    if not talk and speech_done is not None and not speech_done.done():
                        speech_done.set_result(time.monotonic() - t0)
                else:
                    frame = b"\xff" * FRAME
                caller_track.extend(frame)
                await ws.send(frame)
                n += 1
                await asyncio.sleep(max(0.0, start + n * 0.02 - loop.time()))

        async def ack(speak_id: str) -> None:
            await asyncio.sleep(max(0.0, play_end - (time.monotonic() - t0)))
            await send({"type": "playback_finished", "id": speak_id})
            played.setdefault(speak_id, asyncio.Event()).set()

        async def speak(speak_id: str, text: str) -> None:
            played.setdefault(speak_id, asyncio.Event())
            first_audio.setdefault(speak_id, asyncio.Event())
            item["id"], item["first"], item["bytes"] = speak_id, None, 0
            ce = turn_state["caller_end"] or 0.0
            segments.append({"channel": "agent", "id": speak_id, "text": text, "start": None, "end": None,
                             "intent": turn_state["decision"], "latency_s": None,
                             "decide": turn_state["decision_full"],
                             "debug": {"transcript_s": round(turn_state.pop("t_tr", 0) - ce, 3),
                                       "decision_s": round(turn_state.get("t_dec", 0) - ce, 3),
                                       "speak_s": round(time.monotonic() - t0 - ce, 3)}})
            await send({"type": "speak", "id": speak_id, "text": text})

        def classify(ev: dict) -> str:
            if ev.get("handled"):
                return "script"  # the Ermis guard answered
            if ev.get("custom_intent") and ev.get("custom_intent") != "other":
                return "intent"  # the customer's script answers from the matched intent, no LLM
            return "llm"  # no intent matched: this is where a customer would call its LLM

        async def receiver() -> None:
            nonlocal play_end
            async for raw in ws:
                now = time.monotonic() - t0
                if isinstance(raw, bytes):
                    if item["first"] is None:
                        item["first"] = now
                        seg = segments[-1]
                        seg["start"] = round(now, 3)
                        first_audio[seg["id"]].set()
                        if turn_state["caller_end"] is not None and seg["id"] != "g":
                            seg["latency_s"] = round(now - turn_state["caller_end"], 3)
                    start = max(play_end, now)
                    agent_chunks.append([start, raw, item["id"]])
                    item["bytes"] += len(raw)
                    play_end = start + len(raw) / 8000
                    continue
                ev = json.loads(raw)
                kind = ev.get("type")
                events.append({"t": round(now, 3), **{k: v for k, v in ev.items() if k != "audio"}})
                if kind == "session.started":
                    await speak("g", sc["greeting"])
                elif kind == "transcript" and turn_state["k"] >= 0:
                    turn_state.setdefault("t_tr", now)
                    k = turn_state["k"]
                    for s in reversed(segments):
                        if s["channel"] == "caller" and s.get("asr") is None:
                            s["asr"] = ev.get("text")
                            break
                    for kind_, name, typ, desc in turns[k]["slots"]:
                        if kind_ == "extract" and typ == "text":
                            slots_by_id[f"s{k}_{name}"] = {"turn": k, "name": name, "by": "script", "status": "found",
                                                           "value": script_slot(name, ev.get("text") or "")}
                        elif kind_ == "extract":
                            sid = f"x{k}_{name}"
                            slots_by_id[sid] = {"turn": k, "name": name, "by": "ermis"}
                            slot = {"name": name, "type": typ, "description": desc}
                            await send({"type": "extract_slot", "id": sid, "text": ev.get("text"), "slot": slot})
                elif kind == "slot":
                    info = slots_by_id.get(ev.get("id"))
                    if info is not None:
                        info.update({"value": ev.get("value"), "status": ev.get("status"), "t": round(now, 3),
                                     "revised": bool(ev.get("revised"))})
                elif kind == "transcript.revised":
                    for s in reversed(segments):
                        if s["channel"] == "caller" and s.get("asr") is not None:
                            s["asr_revised"] = ev.get("text")
                            break
                elif kind == "decision" and ev.get("utterance_id") and turn_state["k"] >= 0:
                    k = turn_state["k"]
                    if not any(s["id"] == f"r{k}" for s in segments):
                        turn_state["decision"] = ev.get("custom_intent") or ev.get("intent")
                        turn_state["decision_full"] = {
                            "intent": ev.get("custom_intent") or ev.get("intent"),
                            "ermis_intent": ev.get("intent"), "action": ev.get("action"),
                            "complexity": ev.get("complexity"), "confidence": ev.get("custom_intent_confidence"),
                            "answer": ev.get("answer"), "extracted": ev.get("extracted"),
                            "source": classify(ev), "utterance_id": ev.get("utterance_id"),
                        }
                        turn_state["t_dec"] = now
                        await speak(f"r{k}", turns[k]["a"])
                elif kind == "barge_in":
                    sid = ev.get("id")
                    for s in segments:
                        if s["id"] == sid and s["channel"] == "agent" and s["start"] is not None:
                            total = sum(len(c[1]) for c in agent_chunks if c[2] == sid) / 8000
                            cut = now
                            played_s = max(0.0, min(total, cut - s["start"]))
                            s["interrupted"] = {"at": round(cut, 3), "played_s": round(played_s, 2),
                                                "total_s": round(total, 2),
                                                "played_ratio": round(played_s / total, 3) if total else None}
                            s["end"] = round(cut, 3)
                    # drop what the far side had buffered, like a real client does on the interruption
                    kept = []
                    for c in agent_chunks:
                        if c[0] >= now:
                            continue
                        keep = int((now - c[0]) * 8000)
                        kept.append([c[0], c[1][:keep], c[2]])
                    agent_chunks[:] = kept
                    play_end = now
                elif kind == "audio.end":
                    sid = ev.get("id")
                    for s in segments:
                        if s["id"] == sid and s["channel"] == "agent" and not s.get("interrupted"):
                            s["end"] = round(play_end, 3)
                    asyncio.create_task(ack(sid))
                elif kind == "session.ended":
                    ended.set()
                    return

        tasks = [asyncio.create_task(sender()), asyncio.create_task(receiver())]
        await asyncio.wait_for(played.setdefault("g", asyncio.Event()).wait(), 60)
        for k, turn in enumerate(turns):
            barge_at = turn.get("barge_at")
            if barge_at is not None:
                # the caller starts talking while the previous agent line is still playing
                await asyncio.sleep(barge_at)
            else:
                await asyncio.sleep(0.5)  # the caller takes a breath after the agent finishes
            turn_state["k"], turn_state["decision"], turn_state["decision_full"] = k, None, None
            for kind_, name, typ, desc in turn["slots"]:
                if kind_ == "expect":
                    sid = f"e{k}_{name}"
                    slots_by_id[sid] = {"turn": k, "name": name}
                    await send({"type": "expect_slot", "id": sid, "slot": {"name": name, "type": typ, "description": desc}})
            speech_done = asyncio.get_running_loop().create_future()
            start = time.monotonic() - t0
            audio = caller_audio[k]
            talk.extend(audio[j : j + FRAME] for j in range(0, len(audio), FRAME))
            seg = {"channel": "caller", "id": f"c{k}", "text": turn["c"], "start": round(start + 0.15, 3)}
            if barge_at is not None:
                seg["barge_in"] = True
            segments.append(seg)
            seg["end"] = round(await speech_done, 3)
            turn_state["caller_end"] = seg["end"]
            if k + 1 < len(turns) and turns[k + 1].get("barge_at") is not None:
                await asyncio.wait_for(first_audio.setdefault(f"r{k}", asyncio.Event()).wait(), 40)
            else:
                await asyncio.wait_for(played.setdefault(f"r{k}", asyncio.Event()).wait(), 60)
        await asyncio.sleep(2.5)  # late slots (precise reading)
        await send({"type": "end"})
        with __import__("contextlib").suppress(TimeoutError):
            await asyncio.wait_for(ended.wait(), 10)
        ended.set()
        for t in tasks:
            t.cancel()

    # slots go to the agent turn that answered the caller turn
    for info in slots_by_id.values():
        for s in segments:
            if s["id"] == f"r{info['turn']}" and s.get("decide") is not None:
                s["decide"].setdefault("slots", {})[info["name"]] = {
                    k: info.get(k) for k in ("value", "status", "revised", "by") if info.get(k) is not None}
    total = len(caller_track)
    agent_track = bytearray(b"\xff" * (int(max(play_end, total / 8000) * 8000) + 8000))
    for start, chunk, _ in agent_chunks:
        i = int(start * 8000)
        agent_track[i : i + len(chunk)] = chunk
    n = max(len(caller_track), len(agent_track))
    caller_track.extend(b"\xff" * (n - len(caller_track)))
    agent_track = agent_track[:n]
    stereo = array.array("h")
    for a, b in zip(caller_track, agent_track):
        stereo.append(ULAW2LIN[a])
        stereo.append(ULAW2LIN[b])
    with wave.open(str(out) + ".wav", "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(stereo.tobytes())
    meta = {"scenario": args.scenario, "profile": args.profile, "agent_voice": sc["agent_voice"], "voice_sent": voice,
            "priority": args.priority or "balanced (profile default)",
            "tts": {"tier": "pro (k24)" if args.priority == "accuracy" or args.profile == "accuracy" else "adaptive",
                    "verified": False},
            "session_id": session.get("session_id") or session.get("id"),
            "duration_s": round(n / 8000, 2), "segments": segments}
    Path(str(out) + ".json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    Path(str(out) + ".events.json").write_text(json.dumps({"session": {k: v for k, v in session.items() if "token" not in k and "url" not in k}, "events": events}, ensure_ascii=False, indent=1))
    lat = [s["latency_s"] for s in segments if s.get("latency_s") is not None]
    print(f"{out.name}: {meta['duration_s']} s, latências {lat}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--api", default="https://voice-api.live.ermis.ai")
    p.add_argument("--scenario", choices=list(SCENARIOS), default="pizzaria")
    p.add_argument("--profile", default="balanced")
    p.add_argument("--voice", default=None)
    p.add_argument("--priority", default=None, help="transcription_priority override (accuracy pins the k24 voice)")
    p.add_argument("--out", required=True)
    asyncio.run(run(p.parse_args()))


if __name__ == "__main__":
    main()
