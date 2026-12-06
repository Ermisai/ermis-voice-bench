"""O canal de telefone simulado: o que sai do microfone do cliente até chegar ao motor, quadro a quadro (20 ms).

Níveis:

| nível          | SNR      | ruído de fundo                                        | perda de quadros           | eco    |
|----------------|----------|-------------------------------------------------------|----------------------------|--------|
| limpo          | -        | -                                                     | -                          | -      |
| telefone       | 28-35 dB | rosa/marrom (rua, ventilador)                         | -                          | -38 dB |
| ruidoso        | 18-22 dB | + conversa ao longe em rajadas (~25 % do tempo), estalos | 1 %, em rajadas         | -32 dB |
| ruim           | 12-15 dB | + conversa ao longe mais frequente (~45 %)            | 3 % + cortes de 100-300 ms | -28 dB |
| fundo_continuo | 18 dB    | conversa ao fundo SEM PARAR (bar, TV alta): o pior caso para o VAD | 1 %           | -32 dB |

Com conversa ao fundo contínua a 15 dB, o VAD do motor não fecha o turno do cliente (a fala do fundo também é fala)
e o motor transcreve o fundo. Por isso a conversa contínua é um nível à parte, não o "ruidoso".

Os níveis de SNR foram escolhidos para aproximar o WER de ligações telefônicas reais; essa calibragem não foi
verificada (ver a seção de limitações do relatório técnico).

Tudo em 8 kHz, banda de 300 a 3400 Hz, saída μ-law (como o Twilio). Semente fixa por ligação: repetível.
O ruído continua quando o cliente está calado (ouvindo o agente): mede as falsas interrupções.

    canal = Canal("ruidoso", semente=3)
    fala = canal.preparar(audio_8k)            # banda de telefone na fala
    quadro_ulaw, quadro_pcm = canal.quadro(fala[i:i+160], eco=pcm_do_agente_160)
"""

from __future__ import annotations

import asyncio
import os
import audioop
import hashlib
import random
from pathlib import Path

import numpy as np
from scipy.signal import butter, lfilter, sosfilt

AQUI = Path(__file__).parent
RUIDO = AQUI / "cache" / "ruido"
SR = 8_000
QUADRO = 160  # 20 ms
NIVEL_FALA_DB = -20.0  # a fala do cliente chega normalizada aqui (RMS da parte ativa)

NIVEIS = {
    #                SNR do ruído      conversa: fração do tempo, dB abaixo do ruído
    "limpo": dict(snr=None, babble=0.0, babble_db=0, estalos=0.0, perda=0.0, cortes=0.0, eco_db=None),
    "telefone": dict(snr=(28, 35), babble=0.0, babble_db=0, estalos=0.0, perda=0.0, cortes=0.0, eco_db=-38),
    "ruidoso": dict(snr=(18, 22), babble=0.25, babble_db=0, estalos=0.02, perda=0.01, cortes=0.0, eco_db=-32),
    "ruim": dict(snr=(12, 15), babble=0.45, babble_db=0, estalos=0.03, perda=0.03, cortes=0.004, eco_db=-28),
    "fundo_continuo": dict(snr=(18, 18), babble=1.0, babble_db=0, estalos=0.0, perda=0.01, cortes=0.0, eco_db=-32),
    # Varredura de ruído de fundo pela ligação inteira (VAD, turno e STT): só o ruído muda, num SNR fixo
    **{f"est{s}": dict(snr=(s, s), babble=0.0, babble_db=0, estalos=0.0, perda=0.0, cortes=0.0, eco_db=-38) for s in (30, 20, 10, 5)},
    **{f"conv{s}": dict(snr=(s, s), babble=1.0, babble_db=0, estalos=0.0, perda=0.0, cortes=0.0, eco_db=-38, so_conversa=True)
       for s in (20, 10, 5)},
}
_SOS = butter(4, [300, 3400], btype="bandpass", fs=SR, output="sos")


def banda(x: np.ndarray) -> np.ndarray:
    return sosfilt(_SOS, x).astype(np.float32)


def _colorido(n: int, rng: np.random.Generator, expoente: float) -> np.ndarray:
    """Ruído 1/f^expoente (1: rosa, 2: marrom), normalizado."""
    espectro = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / SR)
    f[0] = f[1]
    x = np.fft.irfft(espectro / f ** (expoente / 2), n)
    return (x / (np.sqrt(np.mean(x**2)) + 1e-9)).astype(np.float32)


def _rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(x**2)) + 1e-9)


# ── conversa ao fundo (babble): várias vozes do TTS misturadas, gerado uma vez ─
FRASES_FUNDO = [
    "Ô Maria, vem cá ver isso aqui.", "Foi gol, foi gol do Flamengo!", "Me vê uma água sem gás, por favor.",
    "O ônibus atrasou de novo hoje cedo.", "Desliga essa televisão que eu tô no telefone.",
    "Você viu onde eu deixei a chave do carro?", "Amanhã eu passo lá na sua casa depois do almoço.",
    "Tá tocando o telefone lá dentro, alguém atende.", "Essa fila não anda, já tem meia hora que eu tô aqui.",
    "Próximo, por favor, senha quarenta e dois.", "Nossa, que calor que tá fazendo hoje.",
    "O menino tá chorando, pega ele aí pra mim.", "Vamos almoçar onde hoje, no restaurante da esquina?",
    "A reunião foi remarcada para quinta-feira às três horas.", "Cuidado com o degrau aí na entrada.",
    "Eu falei pra ele que não dava, mas ele insistiu.",
]  # fmt: skip
# Vozes do TTS usadas no babble: ids de voz do seu sintetizador, separados por vírgula (BABBLE_VOICES)
VOZES_FUNDO = [v for v in os.environ.get("BABBLE_VOICES", "").split(",") if v]


async def gerar_babble(segundos: float = 90.0) -> np.ndarray:
    """60-90 s de conversa ao fundo: 4 trilhas de falas sobrepostas, cada uma com pausas, em 8 kHz.

    Precisa de um módulo ``voz`` (não incluído) com ``sintetizar(texto, voz, http) -> np.ndarray`` e ``SR_TTS``,
    ligado ao sintetizador de sua escolha; o resultado fica em cache/ruido/babble.npy."""
    import httpx

    import voz  # harness de síntese do lado do cliente simulado: não faz parte deste repositório

    caminho = RUIDO / "babble.npy"
    if caminho.exists():
        return np.load(caminho)
    rng = random.Random(42)
    n = int(segundos * SR)
    mistura = np.zeros(n, dtype=np.float32)
    async with httpx.AsyncClient() as http:
        for trilha in range(4):
            pos = int(rng.uniform(0, 2) * SR)
            while pos < n:
                frase = rng.choice(FRASES_FUNDO)
                v = f"{os.environ.get('ERMIS_BABBLE_TIER', 'flash')}/{rng.choice(VOZES_FUNDO)}"
                x24 = await voz.sintetizar(frase, v, http)
                from scipy.signal import resample_poly

                x = resample_poly(x24, SR, voz.SR_TTS).astype(np.float32)
                x = x / _rms(x) * rng.uniform(0.5, 1.0)
                fim = min(n, pos + len(x))
                mistura[pos:fim] += x[: fim - pos]
                pos = fim + int(rng.uniform(0.2, 1.5) * SR)
    mistura = banda(mistura)
    mistura /= _rms(mistura)
    RUIDO.mkdir(parents=True, exist_ok=True)
    np.save(caminho, mistura)
    return mistura


_BABBLE: np.ndarray | None = None


def babble() -> np.ndarray:
    global _BABBLE
    if _BABBLE is None:
        caminho = RUIDO / "babble.npy"
        _BABBLE = np.load(caminho) if caminho.exists() else asyncio.run(gerar_babble())
    return _BABBLE


class Canal:
    def __init__(self, nivel: str, semente: int | str = 0):
        if nivel not in NIVEIS:
            raise ValueError(f"nível desconhecido: {nivel}")
        self.nivel = nivel
        self.p = NIVEIS[nivel]
        self.rng = random.Random(f"canal/{nivel}/{semente}")
        g = np.random.default_rng(int(hashlib.sha1(f"canal/{nivel}/{semente}".encode()).hexdigest()[:8], 16))
        self.snr = self.rng.uniform(*self.p["snr"]) if self.p["snr"] else None
        self.pos = 0
        self.perdendo = False  # rajada de perda em andamento
        self.corte_restante = 0  # quadros de corte de sinal (celular sem sinal)
        self.anterior = np.zeros(QUADRO, dtype=np.float32)
        self.pendente = np.zeros(0, dtype=np.float32)  # estalo em andamento
        self.eco_ganho = 10 ** (self.p["eco_db"] / 20) if self.p["eco_db"] is not None else 0.0
        self.eco_atraso = [np.zeros(QUADRO, dtype=np.float32)] * self.rng.randint(4, 9)  # 80-180 ms
        self.estatisticas = {"quadros": 0, "perdidos": 0, "cortados": 0, "estalos": 0}
        if self.snr is None:
            self.fundo = np.zeros(SR * 30, dtype=np.float32)
            return
        # O fundo da ligação: 60 s em loop. Ruído estacionário (rosa + marrom) no SNR sorteado; a conversa ao fundo
        # entra por cima, abafada (passa-baixa: longe do microfone), em rajadas que ocupam a fração do nível
        n = SR * 60
        rosa, marrom = _colorido(n, g, 1.0), _colorido(n, g, 2.0)
        mix = self.rng.uniform(0.3, 0.7) * rosa + self.rng.uniform(0.3, 0.7) * marrom
        mix = banda(mix)
        alvo = 10 ** ((NIVEL_FALA_DB - self.snr) / 20)
        fundo = mix / _rms(mix) * alvo * (0.0 if self.p.get("so_conversa") else 1.0)
        if self.p["babble"]:
            b = babble()
            ini = self.rng.randrange(0, max(1, len(b) - n))
            conversa = np.resize(b[ini:], n)
            lp = butter(2, 1800 / (SR / 2), btype="low", output="sos")
            conversa = sosfilt(lp, conversa).astype(np.float32)
            conversa = conversa / _rms(conversa) * alvo * 10 ** (self.p["babble_db"] / 20)
            if self.p["babble"] < 1.0:
                env = np.zeros(n, dtype=np.float32)
                pos = int(self.rng.uniform(1, 6) * SR)
                while pos < n:
                    dur = int(self.rng.uniform(2, 6) * SR)
                    env[pos : pos + dur] = 1.0
                    media_fora = 4 * (1 - self.p["babble"]) / self.p["babble"]  # rajadas de ~4 s
                    pos += dur + int(self.rng.uniform(0.5, 1.5) * media_fora * SR)
                rampa = np.hanning(int(0.6 * SR)).astype(np.float32)
                env = np.convolve(env, rampa / rampa.sum(), mode="same").astype(np.float32)
                conversa *= env
            fundo = fundo + conversa
        self.fundo = fundo.astype(np.float32)

    def preparar(self, fala: np.ndarray) -> np.ndarray:
        """A fala do cliente na banda de telefone."""
        return banda(fala) if len(fala) else fala

    def _estalo(self) -> np.ndarray:
        """Porta, louça, buzina curta: ruído filtrado com decaimento, 60-250 ms."""
        n = int(self.rng.uniform(0.06, 0.25) * SR)
        x = np.random.default_rng(self.rng.randrange(2**31)).standard_normal(n).astype(np.float32)
        x *= np.exp(-np.linspace(0, self.rng.uniform(3, 8), n)).astype(np.float32)
        b, a = butter(2, self.rng.uniform(600, 2500) / (SR / 2), btype="low")
        x = lfilter(b, a, x).astype(np.float32)
        return x / _rms(x) * 10 ** ((NIVEL_FALA_DB + self.rng.uniform(-6, 2)) / 20)

    def quadro(self, fala: np.ndarray | None = None, eco: np.ndarray | None = None) -> tuple[bytes, np.ndarray]:
        """Um quadro de 20 ms: (μ-law para o motor, PCM float do que foi enviado, para gravar)."""
        x = np.zeros(QUADRO, dtype=np.float32)
        if fala is not None and len(fala):
            x[: len(fala)] += fala[:QUADRO]
        i = self.pos % len(self.fundo)
        f = self.fundo[i : i + QUADRO]
        if len(f) < QUADRO:
            f = np.concatenate([f, self.fundo[: QUADRO - len(f)]])
        x += f
        self.pos += QUADRO
        if self.p["estalos"] and self.rng.random() < self.p["estalos"] / 50:  # ~estalos por segundo
            self.pendente = np.concatenate([self.pendente, self._estalo()])
            self.estatisticas["estalos"] += 1
        if len(self.pendente):
            k = min(QUADRO, len(self.pendente))
            x[:k] += self.pendente[:k]
            self.pendente = self.pendente[k:]
        # Eco residual da voz do agente (o cancelador de eco do celular não é perfeito)
        if self.eco_ganho:
            self.eco_atraso.append(eco if eco is not None else np.zeros(QUADRO, dtype=np.float32))
            x += self.eco_atraso.pop(0) * self.eco_ganho
        # Perda de quadros em rajadas (Gilbert-Elliott simples) e cortes de sinal
        self.estatisticas["quadros"] += 1
        if self.corte_restante > 0:
            self.corte_restante -= 1
            self.estatisticas["cortados"] += 1
            x = np.zeros(QUADRO, dtype=np.float32)
        elif self.p["cortes"] and self.rng.random() < self.p["cortes"]:
            self.corte_restante = self.rng.randint(5, 15) - 1  # 100-300 ms
            self.estatisticas["cortados"] += 1
            x = np.zeros(QUADRO, dtype=np.float32)
        elif self.p["perda"]:
            p_entra = self.p["perda"] / 3  # rajadas de ~3 quadros
            self.perdendo = self.rng.random() < (0.67 if self.perdendo else p_entra)
            if self.perdendo:
                self.estatisticas["perdidos"] += 1
                x = self.anterior * 0.5 if self.rng.random() < 0.5 else np.zeros(QUADRO, dtype=np.float32)
        self.anterior = x
        x = np.clip(x, -1, 1)
        pcm16 = (x * 32767).astype(np.int16).tobytes()
        ulaw = audioop.lin2ulaw(pcm16, 2)
        return ulaw, np.frombuffer(audioop.ulaw2lin(ulaw, 2), dtype=np.int16).astype(np.float32) / 32768


if __name__ == "__main__":  # amostra de cada nível: python canal.py [arquivo de fala 8 kHz]
    import sys

    import soundfile as sf

    fala = sf.read(sys.argv[1], dtype="float32")[0] if len(sys.argv) > 1 else np.zeros(SR * 4, dtype=np.float32)
    for nivel in NIVEIS:
        c = Canal(nivel, semente=1)
        f = c.preparar(np.concatenate([np.zeros(SR // 2, dtype=np.float32), fala, np.zeros(SR, dtype=np.float32)]))
        saida = [c.quadro(f[i : i + QUADRO])[1] for i in range(0, len(f), QUADRO)]
        out = AQUI / "cache" / f"amostra_{nivel}.wav"
        sf.write(out, np.concatenate(saida), SR)
        print(f"{nivel:9} snr={c.snr and round(c.snr, 1)} {c.estatisticas} -> {out}")
