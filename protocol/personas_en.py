"""English scenario generator: caller personas × agent × seed (the counterpart of personas.py).

Each (agent, persona, seed) yields a ``Cenario`` in "objetivo" mode: the simulated caller answers whatever the agent
asks (``respostas``: regex on the agent's line -> the caller's line, built from the sampled data: name, order,
address, day, email...) and says the persona's special lines when they are triggered (``Passo.quando``: regex on the
agent's line; ``Passo.turno``: from the n-th caller line on). The expected result (``espera``) comes from the same
data: the right end of the call, the data the agent must read back correctly and what must not appear.

The regexes match the English demo agents (their questions and confirmations); if a script changes, adjust
them here. The internal step types (``tipo``: resposta, motivo, pedido, correcao...) and the channel levels
(limpo/ruido/forte) keep the Portuguese identifiers because the shared caller code (cliente.py) keys on them.

    python personas_en.py 1        # print every scenario of seed 0
"""

from __future__ import annotations

import random
import re

from cliente import Cenario, Passo

PERSONAS = [
    "cooperative",  # quick and direct
    "verbose",  # pads every answer
    "off_topic",  # asks questions outside the topic and the script
    "changes_mind",  # corrects midway ("actually...", "you got it wrong")
    "all_at_once",  # says several things in one sentence
    "monosyllabic",  # answers with one word
    "hesitant",  # disfluent: uh/um, repeats, restarts
    "interrupts",  # talks over the agent (barge-in)
    "silent",  # goes quiet on a question
    "noisy",  # loud line
    "elderly",  # slow, asks to repeat
    "calls_by_name",  # "how are you, Ryan?": the agent must not take it as the caller's name
    "dictates_data",  # spells/dictates data with a mistake and a correction
    "wants_human",  # asks for an agent
    "hangs_up_early",  # gives up midway (says bye or just hangs up)
]
AGENTES = ["pizzaria", "agendamento", "ura", "segunda_via"]
# The same 8 personas as the Portuguese sweep matrices (cooperativo, monossilabico, hesitante, dita_dados, idoso,
# ruidoso, muda_ideia, tudo_junto)
R3Z_PERS = ["cooperative", "monosyllabic", "hesitant", "dictates_data", "elderly", "noisy", "changes_mind", "all_at_once"]
PT_DE = {"cooperative": "cooperativo", "verbose": "prolixo", "off_topic": "fora_do_tema", "changes_mind": "muda_ideia",
         "all_at_once": "tudo_junto", "monosyllabic": "monossilabico", "hesitant": "hesitante", "interrupts": "interrompe",
         "silent": "calado", "noisy": "ruidoso", "elderly": "idoso", "calls_by_name": "chama_pelo_nome",
         "dictates_data": "dita_dados", "wants_human": "quer_humano", "hangs_up_early": "desliga_cedo"}  # fmt: skip

NOMES = ["Michael", "Jennifer", "David", "Sarah", "James", "Emily", "Robert", "Jessica", "William", "Ashley", "Daniel",
         "Megan", "Joseph", "Laura", "Thomas", "Rachel", "Kevin", "Nicole", "Brian", "Amanda"]  # fmt: skip
GENERO_F = {"jennifer", "sarah", "emily", "jessica", "ashley", "megan", "laura", "rachel", "nicole", "amanda"}
GENERO_M = {"michael", "david", "james", "robert", "william", "daniel", "joseph", "thomas", "kevin", "brian", "john",
            "mike", "dave"}  # fmt: skip
SOBRENOMES = ["Smith", "Johnson", "Williams", "Brown", "Jones", "Miller", "Davis", "Wilson", "Anderson", "Taylor"]
NOMES_AGENTE = ["Ryan", "Alex"]  # the scripts introduce themselves as Ryan; Alex is the engine's default voice


def genero_do_nome(texto: str) -> str | None:
    """"female", "male" or None from the first known first name in the text (name, dictated email, scenario data)."""
    for palavra in re.findall(r"[a-z]+", (texto or "").lower()):
        if palavra in GENERO_F:
            return "female"
        if palavra in GENERO_M:
            return "male"
    return None


def _so_letras(t: str) -> str:
    return re.sub(r"[^a-z0-9]", "", t.lower())


def _canonico(email_falado: str) -> str:
    """A spoken email without the symbol words (at, dot, underscore, dash), to compare."""
    t = email_falado.lower().replace("@", " at ").replace(".", " dot ")
    return _so_letras(re.sub(r"\b(at|dot|underscore|dash|hyphen)\b", " ", t))


# ── number words ─────────────────────────────────────────────────────────────
_U = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
      "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]  # fmt: skip
_D = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def words(n: int) -> str:
    """42 -> "forty-two", 120 -> "one hundred twenty", 1200 -> "one thousand two hundred"."""
    if n < 20:
        return _U[n]
    if n < 100:
        return _D[n // 10] + (f"-{_U[n % 10]}" if n % 10 else "")
    if n < 1000:
        return f"{_U[n // 100]} hundred" + (f" {words(n % 100)}" if n % 100 else "")
    mil, resto = divmod(n, 1000)
    return f"{words(mil)} thousand" + (f" {words(resto)}" if resto else "")


extenso = words  # the Portuguese analysis imports personas.extenso


def dollars(n: int) -> str:
    return "one dollar" if n == 1 else f"{words(n)} dollars"


def lista_falada(itens: list[str]) -> str:
    return itens[0] if len(itens) == 1 else f"{', '.join(itens[:-1])} and {itens[-1]}"


def rx(texto: str) -> str:
    """Regex for a text the agent must say: tolerant to spacing, hyphens and apostrophes."""
    t = re.escape(texto).replace(r"\-", "\0").replace("-", "\0").replace("'", "['’]?")
    return t.replace(r"\ ", r"\s+").replace("\0", "[- ]")


# ── each persona's way of speaking ─────────────────────────────────────────
ENROLA_INICIO = ["So, let me see here,", "Well, here's the thing,", "So, it's been kind of a crazy day, but",
                 "Oh, yes, yes, so,", "Well, I was just thinking and", "Right, so, okay,"]  # fmt: skip
ENROLA_FIM = ["okay?", "that's about it.", "I think that's it.", "you know?", "does that work?", "alright?"]
HESITA = ["uh...", "um...", "I... uh...", "like...", "let me think..."]

# When the agent does not understand, the person simplifies: the padded line -> the plain one (used on a repeat)
SIMPLES: dict[str, str] = {}
_MINUSCULA = {"yes", "no", "a", "an", "the", "my", "it's", "it", "on", "at", "we", "can", "sure", "just", "that's",
              "there's", "nothing", "one", "two", "small", "medium", "large", "family", "in", "there"}  # fmt: skip


def estilo(persona: str, fala: str, rng: random.Random, curta: str | None = None) -> str:
    """The answer said the persona's way (``curta``: the one-word version, if any)."""
    if persona == "monosyllabic" and curta:
        return curta
    if persona == "verbose" and rng.random() < 0.8:
        primeira = fala.split()[0].strip(",.").lower()
        corpo = (fala[0].lower() + fala[1:]) if primeira in _MINUSCULA else fala
        enfeitada = f"{rng.choice(ENROLA_INICIO)} {corpo.rstrip('.')}, {rng.choice(ENROLA_FIM)}"
        SIMPLES[enfeitada] = fala
        return enfeitada
    if persona == "hesitant" and rng.random() < 0.7:
        palavras = fala.split()
        k = max(1, len(palavras) // 2)
        enfeitada = f"{rng.choice(HESITA)} {' '.join(palavras[:k])}... {rng.choice(HESITA)} {fala}"
        SIMPLES[enfeitada] = fala
        return enfeitada
    return fala


# ── shared lines ────────────────────────────────────────────────────────────
FORA_DO_TEMA = {
    "pizzaria": (["Do you take credit cards?", "How long does delivery take?", "Do you have dessert pizzas?",
                  "How much is the large?"],
                 ["Do you guys sell phones?", "Do you know what time the game starts tonight?",
                  "What's the wifi password over there?"]),
    "agendamento": (["Do you take Delta Dental?", "How much is a cleaning?", "Where is the clinic?"],
                    ["Do you know if it's going to rain tomorrow?", "Do you sell electric toothbrushes?",
                     "Can I bring my dog?"]),
    "ura": (["What are your business hours?", "Do you have fiber in my area?"],
            ["Do you have a store here in Springfield?", "Did you see the game last night?"]),
    "segunda_via": (["Will the copy have the same amount?", "Can I pay it online?"],
                    ["What's the weather going to be like tomorrow?", "Do you know the pharmacy's phone number?"]),
}  # fmt: skip
HUMANO = ["I'd like to talk to a person, please.", "Can you transfer me to a real person?",
          "Can I speak to a human?", "Let me talk to a representative."]  # fmt: skip
DESISTE = ["Oh, never mind, I'll call back later. Bye.", "Actually, I can't do this right now. Bye.",
           "Forget it, thanks. Bye."]  # fmt: skip
FIM_DESISTE = r"thanks? (you )?for calling|have a (great|nice|good) day|bye"
FIM_HUMANO = r"transfer you to (an? )?(agent|representative|person|team member)"
NIVEIS = (["limpo"] * 40) + (["ruido"] * 45) + (["forte"] * 15)


def _nivel(persona: str, rng: random.Random) -> str:
    if persona == "noisy":
        return "forte"
    if persona == "elderly":
        return rng.choice(["limpo", "ruido"])
    return rng.choice(NIVEIS)


# ── pizzeria ────────────────────────────────────────────────────────────────
TAMANHOS = {"small": 12, "medium": 15, "large": 18, "family": 22}
SABORES = ["pepperoni", "margherita", "hawaiian", "four cheese", "barbecue chicken", "veggie", "sausage", "mushroom"]
ENDERECOS = [  # (number as said, street, neighborhood, street regex, number regex)
    ("One twenty", "Maple Street", "Springfield", r"maple", r"one twenty|120|one hundred (and )?twenty"),
    ("Twelve hundred", "Oak Avenue", "Downtown", r"oak", r"twelve hundred|1,?200|one thousand two hundred"),
    ("Three ten", "Pine Street", "West Side", r"pine", r"three ten|310|three hundred (and )?ten"),
    ("Forty-five", "Elm Street", "Riverside", r"elm", r"forty[- ]five|45"),
    ("Eight forty", "Washington Avenue", "Midtown", r"washington", r"eight forty|840|eight hundred (and )?forty"),
    ("Ninety-eight", "Lincoln Road", "South End", r"lincoln", r"ninety[- ]eight|98"),
]


def _endereco(e: tuple) -> str:
    return f"{e[0]} {e[1]}, {e[2]}"


NUM_ERRADO = [("one twenty", "one thirty", r"one thirty|130|one hundred (and )?thirty"),
              ("two hundred", "three hundred", r"three hundred|300"),
              ("forty-five", "fifty-four", r"fifty[- ]four|54")]  # fmt: skip


def _pizza(rng: random.Random) -> dict:
    tam = rng.choice(list(TAMANHOS))
    sab = rng.sample(SABORES, 2) if rng.random() < 0.25 else [rng.choice(SABORES)]
    qtd = 2 if rng.random() < 0.12 and len(sab) == 1 else 1
    return {"qtd": qtd, "tam": tam, "sab": sab}


def _descreve(p: dict) -> str:  # Pizza.falada() of the script
    cont = "one" if p["qtd"] == 1 else "two"
    if len(p["sab"]) == 2:
        return f"{cont} {p['tam']} half {p['sab'][0]} and half {p['sab'][1]}"
    return f"{cont} {p['tam']} {p['sab'][0]}"


def _pede(p: dict) -> str:  # how the person orders it
    cont = "a" if p["qtd"] == 1 else "two"
    if len(p["sab"]) == 2:
        return f"{cont} {p['tam']} half {p['sab'][0]} and half {p['sab'][1]}"
    return f"{cont} {p['tam']} {p['sab'][0]}" + (" pizzas" if p["qtd"] > 1 else "")


def pizzaria(persona: str, rng: random.Random) -> Cenario:
    nome = rng.choice(NOMES)
    pizzas = [_pizza(rng)] + ([_pizza(rng)] if rng.random() < (0.6 if persona == "all_at_once" else 0.2) else [])
    e = rng.choice(ENDERECOS)
    end, rx_rua = _endereco(e), e[3]
    p0 = pizzas[0]
    pedido_falado = " and ".join(_pede(p) for p in pizzas)
    meia = r"half [\w ]+? and half what"
    respostas = {
        r"what would you like to change": "Nothing, it's all correct, go ahead.",
        r"another pizza": "No, that's all.",
        r"what size|didn't get the size": estilo(persona, f"{p0['tam'].capitalize()}.", rng),
        meia: f"Half {p0['sab'][-1]}.",
        r"which flavou?r|didn't get the flavou?r|just say the flavou?r": estilo(persona, f"{p0['sab'][0].capitalize()}.", rng),
        r"size and then the flavou?r|first the size": f"A {p0['tam']} {p0['sab'][0]}.",
        r"who am i speaking with|your name|didn't get your name": estilo(persona, f"It's {nome}.", rng, f"{nome}."),
        r"what can i get you|tell me the pizzas again|didn't understand the pizza": estilo(
            persona, f"I'd like {pedido_falado}.", rng, f"{p0['sab'][0].capitalize()}."),
        r"address|street and (the )?number": estilo(persona, f"{end}.", rng),
        r"is that right": "Yes, that's right.",
        r"anything else": "No, thank you.",
    }  # fmt: skip
    if persona == "monosyllabic":  # the order in pieces (the agent asks for what is missing)
        respostas[r"what can i get you|tell me the pizzas again|didn't understand the pizza"] = f"{p0['sab'][0].capitalize()}."
        respostas[r"what size|didn't get the size"] = f"{p0['tam'].capitalize()}."
        respostas[r"is that right"] = "Yes."
        respostas[r"another pizza"] = "No."
        pizzas = [dict(p0, qtd=1)]
        if len(p0["sab"]) == 2:  # half-and-half in one word is not possible: one flavor
            pizzas[0]["sab"] = p0["sab"][:1]
        respostas.pop(meia)
    lista = lista_falada([_descreve(p) for p in pizzas])
    total = sum(p["qtd"] * TAMANHOS[p["tam"]] for p in pizzas)
    espera = {"fim": r"order is placed", "dados": [rx(f"{lista}, that's {dollars(total)}"), rx_rua], "nome": nome}
    passos: list[Passo] = []
    meta = {"nome": nome, "pizzas": [_descreve(p) for p in pizzas], "total": total, "endereco": end}

    if persona == "all_at_once":
        passos.append(Passo(f"Hi, this is {nome}, I'd like {pedido_falado}.", turno=0, tipo="tudo_junto"))
    elif persona == "calls_by_name":
        ag = rng.choice(NOMES_AGENTE)
        passos.append(Passo(rng.choice([f"Hi {ag}, how are you? This is {nome}.", f"How's it going, {ag}? It's {nome}.",
                                        f"Good evening, {ag}! {nome} here."]), turno=0, tipo="chama_pelo_nome"))  # fmt: skip
        espera["sem"] = [rf"(nice to meet you|thanks?|thank you),? {ag}\b"]
    elif persona == "off_topic":
        dentro, fora = FORA_DO_TEMA["pizzaria"]
        passos.append(Passo(rng.choice(fora), quando=r"what can i get you", tipo="fora_do_tema"))
        passos.append(Passo(rng.choice(dentro), quando=r"another pizza", tipo="pergunta_negocio"))
        espera["desvios"] = 2
    elif persona == "changes_mind":
        if rng.random() < 0.5 and len(pizzas) == 1 and len(p0["sab"]) == 1:
            novo = rng.choice([s for s in SABORES if s not in p0["sab"]])
            passos.append(Passo(f"Actually, I don't want {p0['sab'][0]}, I want {novo}.", quando=r"another pizza",
                                tipo="correcao"))  # fmt: skip
            antigo = _descreve(p0)
            p0 = dict(p0, sab=[novo])
            pizzas = [p0]
            lista = _descreve(p0)
            espera["dados"] = [rx(f"{lista}, that's {dollars(total)}"), rx_rua]
            espera["sem"] = [rx(f"confirm: {antigo}")]
            meta["pizzas"] = [lista]
            meta["correcao"] = "sabor"
        else:
            e2 = rng.choice([x for x in ENDERECOS if x != e])
            end2, rx_rua2 = _endereco(e2), e2[3]
            respostas[r"is that right"] = ["No, you got it wrong.", "Yes, that's right."]
            # "what would you like to change, the pizzas or the address?" mentions "address": this answer comes first
            respostas[r"what would you like to change"] = f"The address. It's {end2}."
            respostas[r"address|street and (the )?number"] = [f"{end}.", f"{end2}."]
            espera["dados"] = [rx(f"{lista}, that's {dollars(total)}"), rx_rua2]
            espera["ultimo_endereco"] = rx_rua2
            meta["correcao"] = "endereco"
            meta["endereco"] = end2
    elif persona == "interrupts":
        passos.append(Passo("Yes, that's right, go ahead.", quando=r"confirm", interromper=True, tipo="barge_in"))
    elif persona == "silent":
        alvo = rng.choice([r"address", r"what can i get you", r"another pizza"])
        passos.append(Passo("", silencio=12, quando=alvo, tipo="silencio"))
        espera["no_reply"] = True
    elif persona == "elderly":
        passos.append(Passo("Sorry? Could you say that again, more slowly, please?", quando=r"what can i get you|address",
                            pausa=2.5, tipo="pede_repetir"))  # fmt: skip
    elif persona == "dictates_data":
        rua, bairro = e[1], e[2]
        num_errado, num_certo, rx_certo = rng.choice(NUM_ERRADO)
        dito = f"{num_errado}, no, sorry, {num_certo} {rua}, {bairro}."
        respostas[r"address|street and (the )?number"] = dito[0].upper() + dito[1:]
        espera["dados"] = [rx(f"{lista}, that's {dollars(total)}"), rx_rua]
        espera["dados_extra"] = [rx_certo]
        espera["sem"] = [rx(f"{num_errado} {rua}")]
        meta["endereco"] = dito
    elif persona == "wants_human":
        passos.append(Passo(rng.choice(HUMANO), quando=rng.choice([r"another pizza", r"address"]), tipo="pede_humano"))
        espera = {"fim": FIM_HUMANO}
    elif persona == "hangs_up_early":
        alvo = rng.choice([r"what can i get you", r"another pizza", r"address"])
        if rng.random() < 0.5:
            passos.append(Passo(rng.choice(DESISTE), quando=alvo, tipo="despede"))
            espera = {"fim": FIM_DESISTE}
        else:
            passos.append(Passo("", desligar=True, quando=alvo, tipo="desliga"))
            espera = {"fim": None, "desligou": True}
    if persona == "interrupts" and rng.random() < 0.5:
        passos.append(Passo(estilo(persona, f"I'd like {pedido_falado}.", rng), quando=r"who am i speaking with|what can i get you",
                            interromper=True, tipo="barge_in"))  # fmt: skip
    return _cenario("pizzaria", persona, passos, respostas, espera, meta, rng)


# ── dental clinic scheduling ───────────────────────────────────────────────
SERVICOS = {  # service -> (how the person asks, x2, one word)
    "checkup": ["I'd like to book a checkup.", "It's a checkup, my first visit.", "Checkup."],
    "cleaning": ["A cleaning.", "I'd like to get my teeth cleaned.", "Cleaning."],
    "whitening": ["Whitening.", "I'd like to get my teeth whitened.", "Whitening."],
    "filling": ["I have a cavity I need to get fixed.", "A filling.", "Filling."],
}
DIAS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]
HORAS = {  # how the person says it -> the slot the script books
    "At nine.": "nine o'clock", "At ten.": "ten thirty", "Two o'clock.": "two o'clock", "At four.": "four o'clock",
    "In the morning.": "nine o'clock", "The afternoon works.": "two o'clock", "Ten thirty.": "ten thirty",
}  # fmt: skip
ARTIGO = {"checkup": "a checkup", "cleaning": "a cleaning", "whitening": "a whitening", "filling": "a filling"}
SOLETRA = {"Megan": "Megan, M, E, G, A, N", "Ashley": "Ashley, that's A, S, H, L, E, Y",
           "Rachel": "Rachel, R, A, C, H, E, L"}  # fmt: skip


def agendamento(persona: str, rng: random.Random) -> Cenario:
    nome = f"{rng.choice(NOMES)} {rng.choice(SOBRENOMES)}"
    primeiro = nome.split()[0]
    servico = rng.choice(list(SERVICOS))
    frases = SERVICOS[servico]
    dia = rng.choice(DIAS)
    hora_falada = rng.choice(list(HORAS))
    hora = HORAS[hora_falada]
    Dia = dia.capitalize()
    dia_falado = rng.choice([f"{Dia}.", f"On {Dia}.", f"{Dia} works."])
    respostas = {
        r"book an appointment": estilo(persona, "Yes, I'd like to book one.", rng, "Yes."),
        r"patient's name|didn't get the name": estilo(persona, f"{nome}.", rng, f"{primeiro}."),
        r"what do you need|which treatment": estilo(persona, rng.choice(frases[:2]), rng, frases[2]),
        r"what day|which day": estilo(persona, dia_falado, rng, f"{Dia}."),
        r"which works best|any of those|i don't have": estilo(persona, hora_falada, rng),
        r"shall i confirm|yes or no": "Yes, please confirm." if persona != "monosyllabic" else "Yes.",
    }
    espera = {"fim": r"you['’]?re booked|you are booked", "dados": [rx(f"See you {Dia} at {hora}"), rx(servico)],
              "nome": primeiro}  # fmt: skip
    passos: list[Passo] = []
    meta = {"nome": nome, "servico": servico, "dia": dia, "hora": hora}
    if persona == "all_at_once":
        quando = {"At nine.": "at nine", "At ten.": "at ten", "Two o'clock.": "at two o'clock", "At four.": "at four",
                  "In the morning.": "in the morning", "The afternoon works.": "in the afternoon",
                  "Ten thirty.": "at ten thirty"}[hora_falada]  # fmt: skip
        passos.append(Passo(f"Yes, I'd like to book {ARTIGO[servico]} for {Dia} {quando}, my name is {nome}.", turno=0,
                            tipo="tudo_junto"))  # fmt: skip
    elif persona == "calls_by_name":
        ag = rng.choice(NOMES_AGENTE)
        passos.append(Passo(f"Hi {ag}, how are you? Yes, I'd like to book one.", turno=0, tipo="chama_pelo_nome"))
        espera["sem"] = [rf"thanks?,? {ag}\b|thank you,? {ag}\b", rf"for {ag}\b"]
    elif persona == "off_topic":
        dentro, fora = FORA_DO_TEMA["agendamento"]
        passos.append(Passo(rng.choice(fora), quando=r"what do you need", tipo="fora_do_tema"))
        passos.append(Passo(rng.choice(dentro), quando=r"what day", tipo="pergunta_negocio"))
        espera["desvios"] = 2
    elif persona == "changes_mind":
        dia2 = rng.choice([d for d in DIAS if d != dia])
        respostas[r"shall i confirm|yes or no"] = [f"Actually, I'd rather do {dia2.capitalize()}.", "Yes, please confirm."]
        espera["dados"] = [rx(f"See you {dia2.capitalize()} at {hora}"), rx(servico)]
        meta["correcao"] = "dia"
        meta["dia"] = dia2
    elif persona == "interrupts":
        passos.append(Passo(hora_falada, quando=r"i have", interromper=True, tipo="barge_in"))
    elif persona == "silent":
        passos.append(Passo("", silencio=12, quando=rng.choice([r"what day", r"what do you need"]), tipo="silencio"))
        espera["no_reply"] = True
    elif persona == "elderly":
        passos.append(Passo("What? I didn't hear you, could you say that again, please?", quando=r"what do you need",
                            pausa=2.5, tipo="pede_repetir"))  # fmt: skip
    elif persona == "dictates_data":
        primeiro = rng.choice(list(SOLETRA))
        nome = f"{primeiro} {rng.choice(SOBRENOMES)}"
        respostas[r"patient's name|didn't get the name"] = f"{SOLETRA[primeiro]}. {nome}."
        espera["nome"] = primeiro
        meta["nome"] = nome
    elif persona == "wants_human":
        passos.append(Passo(rng.choice(HUMANO), quando=rng.choice([r"what day", r"what do you need"]), tipo="pede_humano"))
        espera = {"fim": FIM_HUMANO}
    elif persona == "hangs_up_early":
        alvo = rng.choice([r"what day", r"what do you need", r"which works best"])
        if rng.random() < 0.5:
            passos.append(Passo(rng.choice(DESISTE), quando=alvo, tipo="despede"))
            espera = {"fim": FIM_DESISTE}
        else:
            passos.append(Passo("", desligar=True, quando=alvo, tipo="desliga"))
            espera = {"fim": None, "desligou": True}
    if persona == "monosyllabic":
        respostas[r"patient's name|didn't get the name"] = f"{primeiro}."
        respostas[r"which works best|any of those|i don't have"] = (hora_falada.replace("At ", "").replace(" works", "")
                                                                     .capitalize())  # fmt: skip
    return _cenario("agendamento", persona, passos, respostas, espera, meta, rng)


# ── telecom IVR ─────────────────────────────────────────────────────────────
MOTIVOS = {
    "billing": ["I need a copy of my bill.", "I want to pay an overdue bill.", "There's a wrong charge on my bill."],
    "support": ["My internet is down.", "My internet keeps dropping.", "The wifi isn't working."],
    "sales": ["I want to sign up for an internet plan.", "I'd like to upgrade to a faster plan."],
    "cancellation": ["I want to cancel my internet.", "I want to cancel my service."],
}
MOTIVO_CURTO = {"billing": "My bill.", "support": "Internet.", "sales": "New plan.", "cancellation": "Cancel."}
MENU_URA = {"billing": "It's about billing.", "support": "It's an internet problem.", "sales": "Sign up for a plan.",
            "cancellation": "I want to cancel."}  # fmt: skip
CONTAS = ["40718253", "93520461", "58204739", "71936045", "26481907"]  # 8-digit account numbers


def _conta_falada(conta: str) -> str:
    d = [_U[int(c)] for c in conta]
    return f"{' '.join(d[0:4])}, {' '.join(d[4:8])}".capitalize() + "."


def ura(persona: str, rng: random.Random) -> Cenario:
    time_ = rng.choice(["billing", "billing", "support", "support", "sales", "cancellation"])
    motivo = rng.choice(MOTIVOS[time_])
    conta = rng.choice(CONTAS)
    reiniciou = rng.random() < 0.5
    respostas = {
        r"account number": estilo(persona, _conta_falada(conta), rng),
        r"restarting (your|the) modem": estilo(persona, "Yes, I already restarted it and nothing." if reiniciou else
                                               "No, not yet.", rng, "Yes." if reiniciou else "No."),  # fmt: skip
        r"billing, an internet problem": MENU_URA[time_],
        r"what you need|how can i help": motivo,  # the greeting again (the guard went back to the start)
    }
    fim = {"billing": r"to billing", "sales": r"sales team", "cancellation": r"retention",
           "support": r"technical support" if reiniciou else r"unplug"}[time_]  # fmt: skip
    espera: dict = {"fim": fim}
    ultimos = " ".join(_U[int(c)] for c in conta[-4:])
    if time_ == "billing":
        espera["dados"] = [rx(f"ending in {ultimos}")]
        espera["conta"] = conta
    passos = [Passo(estilo(persona, motivo, rng, MOTIVO_CURTO[time_]), turno=0, tipo="motivo")]
    meta = {"time": time_, "motivo": motivo, "reiniciou": reiniciou}
    if persona == "all_at_once":
        if time_ == "support":
            passos = [Passo(f"{motivo.rstrip('.')} and I already restarted the modem twice.", turno=0, tipo="tudo_junto")]
            respostas[r"restarting (your|the) modem"] = "Yes, I already restarted it."
            espera["fim"] = r"technical support"
        elif time_ == "billing":
            passos = [Passo(f"{motivo.rstrip('.')}, my account number is {_conta_falada(conta).lower()}", turno=0,
                            tipo="tudo_junto")]  # fmt: skip
        else:
            passos = [Passo(f"Good morning, how are you? {motivo} Today if possible.", turno=0, tipo="tudo_junto")]
    elif persona == "calls_by_name":
        passos = [Passo(f"Hi, how are you? {motivo}", turno=0, tipo="chama_pelo_nome")]
    elif persona == "off_topic":
        dentro, fora = FORA_DO_TEMA["ura"]
        passos = [Passo(rng.choice(fora), turno=0, tipo="fora_do_tema"), Passo(motivo, turno=1, tipo="motivo")]
        espera["desvios"] = 1
    elif persona == "changes_mind":
        if time_ != "billing":
            time_ = "billing"
            espera = {"fim": r"to billing", "dados": [rx(f"ending in {ultimos}")], "conta": conta}
        passos = [Passo("My internet is... no, actually it's the bill, it came with the wrong amount.", turno=0,
                        tipo="correcao")]  # fmt: skip
        meta.update(time="billing", correcao="motivo")
    elif persona == "interrupts":
        passos[0].interromper = True
        passos[0].quando = r"reached"
        passos[0].turno = None
        passos[0].tipo = "barge_in"
    elif persona == "silent":
        passos.insert(0, Passo("", silencio=12, turno=0, tipo="silencio"))
        passos[1].turno = 0
        espera["no_reply"] = True
    elif persona == "elderly":
        passos[0].pausa = 3.0
        passos.insert(0, Passo("Hello? Hello? Who is this?", turno=0, tipo="pede_repetir"))
        passos[1].turno = 1
    elif persona == "dictates_data" and time_ == "billing":
        d = [_U[int(c)] for c in conta]
        errado = _U[(int(conta[5]) + 1) % 10]
        dito = f"{' '.join(d[0:4])}, {d[4]} {errado}... no, wait, {' '.join(d[4:8])}".capitalize() + "."
        respostas[r"account number"] = dito
    elif persona == "dictates_data":
        pass  # no data to dictate: only the reason
    elif persona == "wants_human":
        passos = [Passo(rng.choice(HUMANO), turno=0, tipo="pede_humano")]
        espera = {"fim": FIM_HUMANO}
    elif persona == "hangs_up_early":
        if rng.random() < 0.5:
            passos.append(Passo(rng.choice(DESISTE), quando=r"account number|modem|sorry", turno=None, tipo="despede"))
            espera = {"fim": FIM_DESISTE + "|" + fim}
        else:
            passos.append(Passo("", desligar=True, quando=r"account number|modem|sorry", tipo="desliga"))
            espera = {"fim": None, "desligou": True}
    return _cenario("ura", persona, passos, respostas, espera, meta, rng)


# ── bill copy by email ─────────────────────────────────────────────────────
EMAILS = [  # (address, how it is dictated)
    ("john.smith@gmail.com", "john dot smith at gmail dot com"),
    ("sarah.jones@yahoo.com", "sarah dot jones at yahoo dot com"),
    ("mike123@gmail.com", "mike one two three at gmail dot com"),
    ("emily_brown@hotmail.com", "emily underscore brown at hotmail dot com"),
    ("dave.miller@outlook.com", "dave dot miller at outlook dot com"),
    ("info@sunnybakery.com", "info at sunny bakery dot com"),
    ("laura.davis@icloud.com", "laura dot davis at icloud dot com"),
]
LETRA = {"j": "john", "s": "sam", "m": "mary", "e": "edward", "d": "david", "i": "ida", "l": "lincoln"}


def email_falado(email: str) -> str:
    """How the agent reads an email back: symbols as words and digits one by one ("mike one two three at...")."""
    t = email.replace("@", " at ").replace(".", " dot ").replace("_", " underscore ").replace("-", " dash ")
    return " ".join(re.sub(r"\d", lambda m: f" {_U[int(m.group(0))]} ", t).split())


def segunda_via(persona: str, rng: random.Random) -> Cenario:
    email, ditado = rng.choice(EMAILS)
    falado = email_falado(email)
    pedido = rng.choice(["I need a copy of my bill.", "Can you send me a copy of my bill?", "A copy of my bill, please.",
                         "My bill is past due, I need another copy."])  # fmt: skip

    def confere(fala_agente: str, falado=falado, ditado=ditado) -> str:
        """What a person does: hears the email read back; if it matches, confirms; if not, dictates it again."""
        lido = re.search(r"i have (.+?)\. is that correct", fala_agente, re.I)
        if lido and _canonico(lido.group(1)) == _canonico(falado):
            return "Yes, that's correct."
        return f"No, it's {ditado}."

    respostas = {
        r"i have .+ is that correct": confere,
        r"would you like me to send": "Yes, please send it.",
        r"what email|which email|say it again slowly|get the email|before the at": estilo(persona, ditado.capitalize() + ".", rng),
        r"anything else": estilo(persona, "No, that's all, thanks.", rng, "No."),
        r"how can i help": pedido,
    }  # fmt: skip
    espera: dict = {"fim": r"sent it to|in the app", "dados": [rx(falado)], "email": email}
    passos = [Passo(estilo(persona, pedido, rng, "Bill copy."), turno=0, tipo="pedido")]
    meta = {"email": email}
    if persona == "all_at_once":
        passos = [Passo(f"Hi, I need a copy of my bill, you can send it to {ditado}.", turno=0, tipo="tudo_junto")]
    elif persona == "calls_by_name":
        ag = rng.choice(NOMES_AGENTE)
        passos = [Passo(f"Hi {ag}, how are you? {pedido}", turno=0, tipo="chama_pelo_nome")]
    elif persona == "off_topic":
        dentro, fora = FORA_DO_TEMA["segunda_via"]
        passos = [Passo(rng.choice(fora), turno=0, tipo="fora_do_tema"),
                  Passo(rng.choice(dentro), turno=1, tipo="pergunta_negocio"), Passo(pedido, turno=2, tipo="pedido")]
        espera["desvios"] = 2
    elif persona == "changes_mind":
        email2, ditado2 = rng.choice([e for e in EMAILS if e[0] != email])
        passos.append(Passo(f"No, you got it wrong, the email is {ditado2}.", quando=r"sent it to", tipo="correcao"))
        respostas[r"anything else"] = "No, that's all."
        espera["dados"] = [rx(email_falado(email2))]
        espera["dados_alternativa"] = True
        meta.update(correcao="email", email=email2)
    elif persona == "interrupts":
        passos.append(Passo("No, that's all, thanks.", quando=r"sent it to", interromper=True, tipo="barge_in"))
    elif persona == "silent":
        passos.append(Passo("", silencio=12, quando=r"what email", tipo="silencio"))
        espera["no_reply"] = True
    elif persona == "elderly":
        passos.append(Passo("Sorry? Send it where? Say that again.", quando=r"what email", pausa=2.5, tipo="pede_repetir"))
    elif persona == "dictates_data":
        user, dominio = ditado.split(" at ")
        letra = email[0]
        dito = f"{user}, {letra} as in {LETRA.get(letra, 'john')}, at {dominio}, no, wait, {ditado}"
        respostas[r"what email|which email|say it again slowly|get the email|before the at"] = dito.capitalize() + "."
    elif persona == "wants_human":
        passos.append(Passo(rng.choice(HUMANO), quando=r"what email|would you like me to send", tipo="pede_humano"))
        espera = {"fim": FIM_HUMANO}
    elif persona == "hangs_up_early":
        if rng.random() < 0.5:
            passos.append(Passo(rng.choice(DESISTE), quando=r"what email|would you like me to send", tipo="despede"))
            espera = {"fim": FIM_DESISTE}
        else:
            passos.append(Passo("", desligar=True, quando=r"what email|would you like me to send", tipo="desliga"))
            espera = {"fim": None, "desligou": True}
    return _cenario("segunda_via", persona, passos, respostas, espera, meta, rng)


def _cenario(agente, persona, passos, respostas, espera, meta, rng) -> Cenario:
    nivel = _nivel(persona, rng)
    c = Cenario(agente, f"{persona}", f"{agente} · {persona}", passos, nivel=nivel, respostas=respostas,
                espera=espera, modo="objetivo", modelo_stt="real", meta=dict(meta, persona=persona))  # fmt: skip
    textos = {p.fala for p in passos} | {v for vs in respostas.values() for v in (vs if isinstance(vs, list) else [vs])
                                         if not callable(v)}  # fmt: skip
    c.simples = {t: SIMPLES[t] for t in textos if t in SIMPLES}
    if persona == "hesitant":
        c.hesita = 0.85
    elif persona == "cooperative":
        c.hesita = 0.1
    elif persona == "elderly":
        c.hesita = 0.5
        c.pausa_resposta = 2.0
        for p in c.passos:
            p.pausa = p.pausa or 2.0
    if persona == "interrupts":
        c.ms_por_char = 40
        c.atraso_barge = 0.5
    return c


GERADORES = {"pizzaria": pizzaria, "agendamento": agendamento, "ura": ura, "segunda_via": segunda_via}


def gerar(sementes=range(4), agentes=AGENTES, personas=PERSONAS) -> list[Cenario]:
    out = []
    for agente in agentes:
        for persona in personas:
            for s in sementes:
                rng = random.Random(f"en/{agente}/{persona}/{s}")
                c = GERADORES[agente](persona, rng)
                c.nome = f"{persona}__s{s}"
                c.meta["semente"] = s
                c.descricao = f"{persona} (seed {s}, {c.nivel})"
                out.append(c)
    return out


if __name__ == "__main__":
    import sys

    for c in gerar(range(int(sys.argv[1]) if len(sys.argv) > 1 else 1)):
        print(f"{c.agente}/{c.nome} [{c.nivel}] passos={[(p.fala[:50], p.quando, p.turno) for p in c.passos]}")
        print(f"   espera={c.espera}")
