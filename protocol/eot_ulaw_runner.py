"""Lightweight eot-bench runner reading pre-converted 8 kHz u-law files from manifest.json."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from pathlib import Path

import httpx
import websockets
from ermis import Ermis, SpeechEnded

QUADRO = 160  # 20 ms at 8 kHz
ANTES_S, DEPOIS_S = 0.6, 3.0


async def um_turno(row: dict, base_dir: Path, porta: int, chave: str, opcoes: dict, ermis: Ermis) -> dict:
    base = f"http://127.0.0.1:{porta}"
    sinal = (base_dir / row["file"]).read_bytes()
    duracao = float(row.get("duration") or len(sinal) / 8000.0)
    async with httpx.AsyncClient(timeout=30) as http:
        r = await http.post(
            f"{base}/v1/voice/sessions",
            headers={"Authorization": f"Bearer {chave}"},
            json={
                "transport": "browser",
                "auto_decide": False,
                **opcoes,
                "metadata": {"bateria": "eot-bench", "id": row["id"]},
            },
        )
        r.raise_for_status()
        s = r.json()
    audio_url = f"ws://127.0.0.1:{porta}/v1/" + s["audio_url"].split("/v1/", 1)[1]
    sep = "&" if "?" in audio_url else "?"
    stream = b"\xff" * int(ANTES_S * 8000) + sinal + b"\xff" * int(DEPOIS_S * 8000)
    eventos: list[dict] = []
    t0: list[float | None] = [None]
    comecou = asyncio.Event()
    fim_audio = asyncio.Event()

    async def microfone(ws) -> None:
        await comecou.wait()
        t0[0] = time.monotonic()
        try:
            for k in range(0, len(stream) // QUADRO):
                await ws.send(stream[k * QUADRO : (k + 1) * QUADRO])
                await asyncio.sleep(max(0.0, t0[0] + (k + 1) * 0.02 - time.monotonic()))
        finally:
            fim_audio.set()

    async with ermis.connect(s["control_url"]) as call:
        async with websockets.connect(f"{audio_url}{sep}session_token={s['session_token']}", max_size=None) as ws:
            tarefa = asyncio.create_task(microfone(ws))

            async def esvaziar() -> None:
                try:
                    async for _ in ws:
                        pass
                except websockets.ConnectionClosed:
                    pass

            leitor = asyncio.create_task(esvaziar())

            async def ouvir() -> None:
                async for ev in call:
                    if ev.type == "session.started":
                        comecou.set()
                    if ev.type in ("speech.started", "speech.ended") and t0[0] is not None:
                        eventos.append({"type": ev.type, "t": round(time.monotonic() - t0[0] - ANTES_S, 3)})
                        if isinstance(ev, SpeechEnded):
                            await call.done_processing()
                    if ev.type == "session.ended":
                        t = round(time.monotonic() - t0[0] - ANTES_S, 3) if t0[0] else None
                        eventos.append({"type": "session.ended", "t": t, "reason": ev.raw.get("reason")})
                        return

            ouvinte = asyncio.create_task(ouvir())
            try:
                await asyncio.wait_for(comecou.wait(), 10)
            except asyncio.TimeoutError:
                comecou.set()
            await fim_audio.wait()
            await asyncio.sleep(0.3)
            try:
                await call.end()
                await asyncio.wait_for(ouvinte, 5)
            except Exception:
                ouvinte.cancel()
            tarefa.cancel()
            leitor.cancel()
    return {"id": row["id"], "duracao": duracao, "eventos": eventos}


async def principal(a) -> None:
    if not a.chave:
        raise SystemExit("Provide --chave or set ERMIS_API_KEY")
    base_dir = Path(a.dados_dir)
    rows = json.loads((base_dir / "manifest.json").read_text())[: a.max or None]
    saida = Path(a.saida_dir) / a.config / "pt.jsonl"
    saida.parent.mkdir(parents=True, exist_ok=True)
    feitos = {json.loads(x)["id"] for x in saida.read_text().splitlines() if '"erro"' not in x} if saida.exists() else set()
    rows = [r for r in rows if r["id"] not in feitos]
    opcoes = json.loads(a.opcoes)
    (saida.parent / "opcoes.json").write_text(json.dumps({"porta": a.porta, "opcoes": opcoes}, indent=1))
    sem = asyncio.Semaphore(a.p)
    ermis = Ermis(api_key=a.chave, base_url=f"http://127.0.0.1:{a.porta}")
    n = [0]
    t_ini = time.time()

    async def um(row: dict) -> None:
        async with sem:
            res: dict = {}
            dur = float(row.get("duration") or (base_dir / row["file"]).stat().st_size / 8000.0)
            for _ in range(3):
                try:
                    res = await asyncio.wait_for(
                        um_turno(row, base_dir, a.porta, a.chave, opcoes, ermis),
                        dur + ANTES_S + DEPOIS_S + 30,
                    )
                    break
                except Exception as e:
                    res = {"id": row["id"], "erro": repr(e)[:200]}
                    await asyncio.sleep(2)
            with saida.open("a") as f:
                f.write(json.dumps(res) + "\n")
            n[0] += 1
            if n[0] % 50 == 0:
                print(f"{a.config}/pt: {n[0]}/{len(rows)} em {time.time() - t_ini:.0f}s", flush=True)

    await asyncio.gather(*(um(r) for r in rows))
    print(f"{a.config}/pt: fim ({n[0]} turnos em {time.time() - t_ini:.0f}s)", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--porta", type=int, default=18100)
    p.add_argument("--chave", default=os.environ.get("ERMIS_API_KEY", ""))
    p.add_argument("--dados-dir", required=True)
    p.add_argument("--saida-dir", required=True)
    p.add_argument("--config", required=True)
    p.add_argument("--opcoes", default="{}")
    p.add_argument("-p", type=int, default=6)
    p.add_argument("--max", type=int, default=0)
    asyncio.run(principal(p.parse_args()))
