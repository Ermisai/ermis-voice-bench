"""Gerador de cenários da bateria gigante: personas de cliente × agente × semente.

Cada (agente, persona, semente) gera um ``Cenario`` no modo "objetivo": o cliente simulado responde ao que o agente
perguntar (``respostas``, a partir dos dados sorteados: nome, pedido, endereço, dia, e-mail...) e diz as falas
especiais da persona quando elas são disparadas (``Passo.quando``: regex na fala do agente; ``Passo.turno``: a
partir da n-ésima fala). O resultado esperado (``espera``) sai dos mesmos dados: o fim certo da ligação, os dados
que o agente precisa repetir certo e o que não pode aparecer. ``Cenario.meta`` guarda a persona, a semente e os
dados sorteados (a análise agrupa por eles).

    from personas import gerar
    cenarios = gerar(sementes=range(4))           # 4 agentes × 15 personas × 4 sementes

As regex seguem os textos dos agentes de demonstração (o que eles dizem e como confirmam); para outro agente,
ajuste as regex daqui. ``cliente`` (Cenario, Passo) e ``ditado/normaliza`` fazem parte do harness da bateria, que não
está neste repositório.
"""

from __future__ import annotations

import random
import re

from cliente import Cenario, Passo

PERSONAS = [
    "cooperativo",  # rápido e direto
    "prolixo",  # enrola em toda resposta
    "fora_do_tema",  # faz perguntas fora do tema e do roteiro
    "muda_ideia",  # corrige no meio ("na verdade...", "você entendeu errado")
    "tudo_junto",  # diz várias coisas numa frase só
    "monossilabico",  # responde com uma palavra
    "hesitante",  # disfluente: hesita, repete, recomeça
    "interrompe",  # fala por cima do agente (barge-in)
    "calado",  # fica calado numa pergunta
    "ruidoso",  # linha com ruído forte
    "idoso",  # lento, pede para repetir
    "chama_pelo_nome",  # "tudo bem, Rafael?": o agente não pode achar que é o nome do cliente
    "dita_dados",  # soletra/dita dados com erro e correção
    "quer_humano",  # pede um atendente
    "desliga_cedo",  # desiste no meio (despede-se ou só desliga)
]
AGENTES = ["pizzaria", "agendamento", "ura", "segunda_via"]

NOMES = ["Marcos", "Juliana", "Pedro", "Fernanda", "João", "Thaís", "Wellington", "Raimunda", "Joelma", "Lucas",
         "Beatriz", "Antônio", "Francisca", "Gabriel", "Larissa", "Sebastião", "Kelly", "Rafaela", "Cláudio", "Vitória"]  # fmt: skip
# Gênero dos primeiros nomes (dos sorteados, dos e-mails e dos cenários do modo 2): a voz do cliente segue o nome
GENERO_F = {"juliana", "fernanda", "thaís", "thais", "raimunda", "joelma", "beatriz", "francisca", "larissa", "kelly",
             "rafaela", "vitória", "vitoria", "ana", "maria"}  # fmt: skip
GENERO_M = {"marcos", "pedro", "joão", "joao", "wellington", "lucas", "antônio", "antonio", "gabriel", "sebastião",
              "sebastiao", "cláudio", "claudio", "john"}  # fmt: skip


def _so_letras(t: str) -> str:
    """Para comparar o e-mail lido de volta com o ditado: sem acento, espaço nem pontuação."""
    import unicodedata

    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", t.lower()).encode("ascii", "ignore").decode())


def _canonico(email_falado: str) -> str:
    """O e-mail lido em voz alta, sem as palavras de símbolo (arroba, ponto, underline), para comparar."""
    return _so_letras(re.sub(r"\b(arroba|ponto|underline|tra[çc]o|h[íi]fen)\b", " ", email_falado.lower()))


CONFERE = r"s[óo] pra confirmar"  # o agente lê de volta um dado ouvido com dúvida (Ermis Voice 0.5.0)


# ── ditado (01/11, motor 0.5.1): o motor lê o dado de volta ("O seu nome é X?", "O CPF é ...?"), pede de novo o que
# não valida ("faltou um pedaço", "não confere") e o resto de um valor dito pela metade ("E o resto?"). A pessoa
# confere o que ouviu com o que disse: confirma ou corrige (nunca confirma um valor errado)
def _normaliza():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).parent / "ditado"))
    import normaliza

    return normaliza


def _lido_digitos(fala: str) -> str:
    """Os dígitos de um valor lido de volta, por extenso, agrupados ou não ("zero sessenta e dois, nove...")."""
    return _normaliza().digitos(fala).direto


def leituras(**valores) -> dict:
    """As respostas às leituras de volta do motor, para pôr antes das outras (a ordem conta: "O CPF é..." casaria
    com a pergunta do CPF). ``valores``: nome=(nome, como dizer), endereco=(confere), cpf/telefone/cep=(dígitos,
    como dizer), email=(falado, como dizer), data=((a, m, d), como dizer)."""
    out: dict = {}
    if "nome" in valores:
        nome, dito = valores["nome"]

        def confere_nome(fala: str, nome=nome, dito=dito) -> str:
            lido = re.search(r"o seu nome [ée] ([^?.,!]+)", fala, re.I)
            return "Isso." if lido and _mesmo_nome(lido.group(1), nome.split()[0]) else f"Não, é {dito}"

        out[r"o seu nome [ée]"] = confere_nome
    if "endereco" in valores:
        out[r"o endere[çc]o [ée]"] = valores["endereco"]
    for chave, rotulo in (("cpf", r"o cpf"), ("telefone", r"o telefone"), ("cep", r"o cep")):
        if chave in valores:
            digitos, dito = valores[chave]

            def confere_num(fala: str, digitos=digitos, dito=dito, chave=chave) -> str:
                lido = _lido_digitos(fala.split(" é ", 1)[-1])
                if chave == "telefone":
                    lido, digitos = lido.lstrip("0"), digitos.lstrip("0")
                return "Isso, está certo." if lido == digitos else f"Não. É {dito}"

            out[rf"{rotulo} [ée] "] = confere_num
    if "email" in valores:
        falado, dito = valores["email"]

        def confere_email(fala: str, falado=falado, dito=dito) -> str:
            lido = re.search(r"o e-?mail [ée] (.+?)\?", fala, re.I)
            return "Isso, está certo." if lido and _canonico(lido.group(1)) == _canonico(falado) else f"Não, é {dito}"

        out[r"o e-?mail [ée] "] = confere_email
    if "data" in valores:
        ymd, dito = valores["data"]

        def confere_data(fala: str, ymd=ymd, dito=dito) -> str:
            return "Isso." if _normaliza().data(fala.split(" é ", 1)[-1]) == ymd else f"Não, é {dito}"

        out[r"a data [ée] "] = confere_data
    return out


# Os dados novos do ditado: telefone celular, CEP e data de nascimento, e como a pessoa os dita
CEPS = ["74320120", "01310100", "74215010", "30140071", "74810100"]
_MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
          "novembro", "dezembro"]  # fmt: skip


def _blocos(d: str, rng: random.Random, meia: bool = True) -> str:
    """ "9966" -> "nove nove meia meia" ("meia" às vezes, como ao telefone)."""
    usa_meia = meia and rng.random() < 0.5
    return " ".join("meia" if c == "6" and usa_meia else _U[int(c)] for c in d)


def telefone(rng: random.Random, em_partes: bool = False) -> tuple[str, str]:
    """(dígitos com DDD, como dizer): "sessenta e dois, nove nove meia meia um, dois três quatro cinco"."""
    ddd = rng.choice(["62", "11"])
    numero = "9" + "".join(str(rng.randint(0, 9)) for _ in range(8))
    falado_ddd = {"62": rng.choice(["sessenta e dois", "zero sessenta e dois"]), "11": rng.choice(["onze", "zero onze"])}[ddd]
    corte = " ~~ " if em_partes else ", "
    dito = f"{falado_ddd}, {_blocos(numero[:5], rng)}{corte}{_blocos(numero[5:], rng)}"
    return ddd + numero, dito[0].upper() + dito[1:] + "."


def cep(rng: random.Random) -> tuple[str, str]:
    """(dígitos, como dizer): agrupado ("setenta e quatro mil trezentos e vinte, cento e vinte") ou dígito a dígito."""
    c = rng.choice(CEPS)
    if rng.random() < 0.5 and c[0] != "0":
        dito = f"{extenso(int(c[:5]))}, {extenso(int(c[5:])) if int(c[5:]) else 'zero zero zero'}"
    else:
        dito = f"{_blocos(c[:5], rng, False)}, {_blocos(c[5:], rng, False)}"
    return c, dito[0].upper() + dito[1:] + "."


def nascimento(rng: random.Random) -> tuple[tuple[int, int, int], str]:
    """((ano, mês, dia), como dizer): "quinze do três de oitenta e cinco" ou "quinze de março de mil novecentos..."."""
    a, m, d = rng.randint(1950, 2002), rng.randint(1, 12), rng.randint(1, 28)
    dia = "primeiro" if d == 1 else extenso(d)
    if rng.random() < 0.5:
        dito = f"{dia} do {extenso(m)} de {extenso(a % 100) if a % 100 else 'dois mil'}"
    else:
        dito = f"{dia} de {_MESES[m - 1]} de {extenso(a)}"
    return (a, m, d), dito[0].upper() + dito[1:] + "."


def _mesmo_nome(lido: str, nome: str) -> bool:
    return _so_letras(lido)[:4] == _so_letras(nome)[:4]


def _digitos(fala: str) -> str:
    """Os dígitos de um número lido de volta, por extenso ou não ("um dois três, ..." -> "123...")."""
    nomes = {n: str(i) for i, n in enumerate(_U)} | {"tres": "3", "meia": "6"}
    return "".join(nomes.get(w, w if w.isdigit() else "") for w in re.findall(r"[a-zà-ú]+|\d+", fala.lower()))


def genero_do_nome(texto: str) -> str | None:
    """"female", "male" ou None pelo 1º nome que aparece no texto (nome, e-mail ditado ou dados do cenário)."""
    import re

    for palavra in re.findall(r"[a-zà-ú]+", (texto or "").lower()):
        if palavra in GENERO_F:
            return "female"
        if palavra in GENERO_M:
            return "male"
    return None


SOBRENOMES = ["Souza", "Silva", "Oliveira", "Pereira", "Lima", "Costa", "Rodrigues", "Almeida", "Nascimento", "Gomes"]
NOMES_AGENTE = ["Rafael", "Alex"]  # o roteiro se apresenta como Rafael; a voz padrão do motor chama Alex

# ── números por extenso (port de numberWords dos roteiros) ──────────────────
_U = ["zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove"]
_T = ["dez", "onze", "doze", "treze", "catorze", "quinze", "dezesseis", "dezessete", "dezoito", "dezenove"]
_D = ["", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa"]
_C = ["", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos", "seiscentos", "setecentos", "oitocentos",
      "novecentos"]  # fmt: skip


def extenso(n: int) -> str:
    if n < 10:
        return _U[n]
    if n < 20:
        return _T[n - 10]
    if n < 100:
        return _D[n // 10] + (f" e {_U[n % 10]}" if n % 10 else "")
    if n == 100:
        return "cem"
    if n < 1000:
        return _C[n // 100] + (f" e {extenso(n % 100)}" if n % 100 else "")
    mil, resto = divmod(n, 1000)
    cabeca = "mil" if mil == 1 else f"{extenso(mil)} mil"
    if not resto:
        return cabeca
    return f"{cabeca}{' e' if resto < 100 or resto % 100 == 0 else ''} {extenso(resto)}"


def reais(n: int) -> str:
    return "um real" if n == 1 else f"{extenso(n)} reais"


def lista_falada(itens: list[str]) -> str:
    return itens[0] if len(itens) == 1 else f"{', '.join(itens[:-1])} e {itens[-1]}"


def rx(texto: str) -> str:
    """Regex tolerante a espaços e acentos de um texto que o agente precisa dizer."""
    t = re.escape(texto)
    for a, b in (("á", "[áa]"), ("é", "[ée]"), ("í", "[íi]"), ("ó", "[óo]"), ("ú", "[úu]"), ("ã", "[ãa]"),
                 ("ç", "[çc]"), ("ê", "[êe]"), ("ô", "[ôo]")):  # fmt: skip
        t = t.replace(a, b)
    return t.replace(r"\ ", r"\s+")


# ── estilo de fala de cada persona ──────────────────────────────────────────
ENROLA_INICIO = ["Então, deixa eu ver aqui,", "Olha, é o seguinte,", "Então, hoje tá tudo meio corrido aqui, mas",
                 "Ah, sim, sim, então,", "Bom, eu tava pensando aqui e", "Pois é, então, olha,"]  # fmt: skip
ENROLA_FIM = ["tá bom?", "é isso aí.", "acho que é isso.", "entendeu?", "pode ser assim?", "beleza?"]
HESITA = ["é...", "hã...", "eu... é...", "tipo assim...", "deixa eu ver..."]


# Quando o agente não entende, a pessoa simplifica: a fala enfeitada -> a fala simples (o cliente usa na repetição)
SIMPLES: dict[str, str] = {}
_MINUSCULA = {"eu", "quero", "queria", "uma", "um", "sim", "não", "pode", "na", "no", "às", "de", "é", "já", "preciso",
              "minha", "meu", "o", "a", "veio", "tenho", "segunda", "terça", "quarta", "quinta", "sexta", "sábado"}  # fmt: skip


def estilo(persona: str, fala: str, rng: random.Random, curta: str | None = None) -> str:
    """A resposta dita no jeito da persona (``curta``: a versão de uma palavra, se houver)."""
    if persona == "monossilabico" and curta:
        return curta
    if persona == "prolixo" and rng.random() < 0.8:
        primeira = fala.split()[0].strip(",.").lower()
        corpo = (fala[0].lower() + fala[1:]) if primeira in _MINUSCULA else fala
        enfeitada = f"{rng.choice(ENROLA_INICIO)} {corpo.rstrip('.')}, {rng.choice(ENROLA_FIM)}"
        SIMPLES[enfeitada] = fala
        return enfeitada
    if persona == "hesitante" and rng.random() < 0.7:
        palavras = fala.split()
        k = max(1, len(palavras) // 2)
        enfeitada = f"{rng.choice(HESITA)} {' '.join(palavras[:k])}... {rng.choice(HESITA)} {fala}"
        SIMPLES[enfeitada] = fala
        return enfeitada
    return fala


# ── dados por agente ────────────────────────────────────────────────────────
TAMANHOS = {"pequena": 39, "média": 49, "grande": 59, "família": 69}
SABORES = ["calabresa", "mussarela", "margherita", "portuguesa", "frango com catupiry", "quatro queijos", "pepperoni",
           "chocolate"]  # fmt: skip
ENDERECOS = [  # (como a pessoa fala, regex da rua, regex do número)
    ("Rua das Flores, número cento e vinte, Jardim América", r"flores", r"cento e vinte|120"),
    ("Avenida Goiás, mil e duzentos, Centro", r"goi[áa]s", r"mil e duzentos|1\.?200"),
    ("Rua Treze de Maio, trezentos e dez, Setor Oeste", r"treze de maio|13 de maio", r"trezentos e dez|310"),
    ("Alameda dos Anjos, quarenta e cinco, Vila Nova", r"anjos", r"quarenta e cinco|45"),
    ("Rua Joaquim Nabuco, oitocentos e quarenta, Bela Vista", r"nabuco", r"oitocentos e quarenta|840"),
    ("Avenida Brasil, noventa e oito, Setor Sul", r"brasil", r"noventa e oito|98"),
]
EMAILS = [  # (endereço, como se dita)
    ("lucas.silva@gmail.com", "lucas ponto silva arroba gmail ponto com"),
    ("ana.souza@hotmail.com", "ana ponto souza arroba hotmail ponto com"),
    ("pedro123@gmail.com", "pedro um dois três arroba gmail ponto com"),
    ("maria_costa@hotmail.com.br", "maria underline costa arroba hotmail ponto com ponto br"),
    ("joao.pereira@yahoo.com.br", "joão ponto pereira arroba yahoo ponto com ponto br"),
    ("contato@padariasol.com.br", "contato arroba padaria sol ponto com ponto br"),
    ("bia.lima@outlook.com", "bia ponto lima arroba outlook ponto com"),
]
SERVICOS = {  # serviço -> (como a pessoa pede, uma palavra)
    "avaliação": ["Queria fazer uma avaliação.", "É uma consulta, primeira vez.", "Avaliação."],
    "limpeza": ["Uma limpeza.", "Queria fazer uma limpeza nos dentes.", "Limpeza."],
    "clareamento": ["Clareamento.", "Queria fazer um clareamento.", "Clareamento."],
    "restauração": ["Tenho uma cárie pra tratar.", "Uma restauração.", "Restauração."],
}
DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado"]
HORAS = {  # como a pessoa fala -> o horário que o roteiro marca
    "Às nove.": "nove horas", "Às dez.": "dez e meia", "Às duas da tarde.": "duas da tarde",
    "Às quatro.": "quatro da tarde", "De manhã.": "nove horas", "Pode ser à tarde.": "duas da tarde",
    "Dez e meia.": "dez e meia",
}  # fmt: skip
CPFS = ["123.456.789-09", "987.654.321-00", "529.982.247-25", "111.444.777-35", "390.533.447-05"]

FORA_DO_TEMA = {
    "pizzaria": (["Vocês aceitam pix?", "Quanto tempo demora a entrega?", "Tem pizza doce?", "Quanto custa a grande?"],
                 ["Vocês vendem celular?", "Você sabe que horas começa o jogo hoje?", "Qual a senha do wi-fi daí?"]),
    "agendamento": (["Vocês aceitam Amil?", "Quanto custa a limpeza?", "Onde fica a clínica?"],
                    ["Você sabe se vai chover amanhã?", "Vocês vendem escova elétrica?", "Posso levar meu cachorro?"]),
    "ura": (["Qual o horário de atendimento de vocês?", "Vocês têm fibra no meu bairro?"],
            ["Vocês têm loja física aqui em Goiânia?", "Você sabe o resultado do jogo de ontem?"]),
    "segunda_via": (["A segunda via sai com o mesmo valor?", "Dá pra pagar com pix?"],
                    ["Qual a previsão do tempo pra amanhã?", "Você sabe o telefone da farmácia?"]),
}  # fmt: skip
HUMANO = ["Quero falar com um atendente, por favor.", "Me passa pra uma pessoa de verdade?",
          "Posso falar com um humano?", "Quero falar com uma pessoa."]  # fmt: skip
DESISTE = ["Ah, deixa pra lá, depois eu ligo. Tchau.", "Olha, agora não dá, tchau.", "Esquece, obrigado, tchau."]
FIM_DESISTE = r"agrade[çc]o|tenha um [óo]timo dia|at[ée] mais|tchau"
FIM_HUMANO = r"passar pr[ao] (um )?atendente|passar pro atendimento"
NIVEIS = (["limpo"] * 40) + (["ruido"] * 45) + (["forte"] * 15)


def _nivel(persona: str, rng: random.Random) -> str:
    if persona == "ruidoso":
        return "forte"
    if persona == "idoso":
        return rng.choice(["limpo", "ruido"])
    return rng.choice(NIVEIS)


# ── pizzaria ────────────────────────────────────────────────────────────────
FEMININOS = {"Juliana", "Fernanda", "Thaís", "Raimunda", "Joelma", "Beatriz", "Francisca", "Larissa", "Kelly",
             "Rafaela", "Vitória"}


def _art(nome: str) -> str:
    return "a" if nome.split()[0] in FEMININOS else "o"


def _pizza(rng: random.Random) -> dict:
    tam = rng.choice(list(TAMANHOS))
    if rng.random() < 0.25:
        sab = rng.sample([s for s in SABORES if s != "chocolate"], 2)
    else:
        sab = [rng.choice(SABORES)]
    qtd = 2 if rng.random() < 0.12 and len(sab) == 1 else 1
    return {"qtd": qtd, "tam": tam, "sab": sab}


def _descreve(p: dict) -> str:  # describe() do roteiro
    cont = "uma" if p["qtd"] == 1 else "duas"
    tam = f" {p['tam']}{'s' if p['qtd'] > 1 else ''}"
    sab = f" meio {p['sab'][0]} e meio {p['sab'][1]}" if len(p["sab"]) == 2 else f" de {p['sab'][0]}"
    return f"{cont}{tam}{sab}"


def _pede(p: dict) -> str:  # como a pessoa pede
    cont = "uma" if p["qtd"] == 1 else "duas"
    tam = p["tam"] + ("s" if p["qtd"] > 1 else "")
    if len(p["sab"]) == 2:
        return f"{cont} {tam} meio {p['sab'][0]} e meio {p['sab'][1]}"
    return f"{cont} {tam} de {p['sab'][0]}"


def pizzaria(persona: str, rng: random.Random) -> Cenario:
    nome = rng.choice(NOMES)
    pizzas = [_pizza(rng)] + ([_pizza(rng)] if rng.random() < (0.6 if persona == "tudo_junto" else 0.2) else [])
    end, rx_rua, rx_num = rng.choice(ENDERECOS)
    p0 = pizzas[0]
    pedido_falado = " e ".join(_pede(p) for p in pizzas)
    certo = {"end": end, "rua": rx_rua, "num": rx_num}  # o endereço que a pessoa acabou de dizer (muda com a persona)

    def confere(fala_agente: str) -> str:
        """Como a pessoa faz quando o agente lê de volta o nome ou o endereço: confirma ou corrige."""
        lido = re.search(r"seu nome [ée] ([^?.,!]+)", fala_agente, re.I)
        if lido:
            return "Isso." if _mesmo_nome(lido.group(1), nome) else f"Não, é {nome}."
        bate = re.search(certo["rua"], fala_agente, re.I) and re.search(certo["num"], fala_agente, re.I)
        return "Isso, tá certo." if bate else f"Não. É {certo['end']}."

    respostas = {
        CONFERE: confere,
        r"o que voc[êe] quer mudar": "Nada, tá certo, pode confirmar.",
        r"mais alguma pizza|quer mais alguma": "Não, só isso.",
        r"de que tamanho|n[ãa]o peguei o tamanho": estilo(persona, f"{p0['tam'].capitalize()}.", rng),
        r"qual sabor|qual vai ser|de qual sabor|n[ãa]o peguei o sabor|s[óo] o sabor": estilo(
            persona, f"{p0['sab'][0].capitalize()}.", rng),
        r"tamanho e o sabor|primeiro o tamanho": f"Uma {p0['tam']} de {p0['sab'][0]}.",
        r"com quem eu falo|seu nome|n[ãa]o peguei seu nome": estilo(persona, f"{nome}.", rng, f"{nome}."),
        r"o que vai ser|me fala de novo as pizzas|n[ãa]o entendi a pizza": estilo(
            persona, f"Eu queria {pedido_falado}.", rng, f"{_pede(p0).split(' de ')[-1].capitalize()}."),
        r"endere[çc]o|rua, o n[úu]mero": estilo(persona, f"{end}.", rng),
        r"t[áa] certinho": "Pode confirmar.",
        r"mais alguma coisa": "Não, obrigado.",
    }
    # monossilábico: o pedido em partes (o agente pergunta o que falta)
    if persona == "monossilabico":
        respostas[r"o que vai ser|me fala de novo as pizzas|n[ãa]o entendi a pizza"] = f"{p0['sab'][0].capitalize()}."
        respostas[r"de que tamanho|n[ãa]o peguei o tamanho"] = f"{p0['tam'].capitalize()}."
        respostas[r"t[áa] certinho"] = "Sim."
        respostas[r"mais alguma pizza|quer mais alguma"] = "Não."
        pizzas = [dict(p0, qtd=1)]
        if len(p0["sab"]) == 2:  # meio a meio numa palavra não dá: um sabor só
            pizzas[0]["sab"] = p0["sab"][:1]
    lista = lista_falada([_descreve(p) for p in pizzas])
    total = sum(p["qtd"] * TAMANHOS[p["tam"]] for p in pizzas)
    espera = {"fim": r"pedido feito", "dados": [rx(f"{lista}, dá {reais(total)}"), rx_rua],
              "nome": nome}  # fmt: skip
    passos: list[Passo] = []
    meta = {"nome": nome, "pizzas": [_descreve(p) for p in pizzas], "total": total, "endereco": end}

    if persona == "tudo_junto":
        passos.append(Passo(f"Oi, aqui é {_art(nome)} {nome}, eu queria {pedido_falado}.",
                            turno=0, tipo="tudo_junto"))
    elif persona == "chama_pelo_nome":
        ag = rng.choice(NOMES_AGENTE)
        passos.append(Passo(rng.choice([f"Oi {ag}, tudo bem? Aqui é {_art(nome)} {nome}.",
                                        f"Tudo bem, {ag}? Quem fala é {nome}.", f"Boa noite, {ag}! {nome} aqui."]),
                            turno=0, tipo="chama_pelo_nome"))  # fmt: skip
        espera["sem"] = [rf"(prazer|obrigad[oa]),? {ag}\b"]
    elif persona == "fora_do_tema":
        dentro, fora = FORA_DO_TEMA["pizzaria"]
        passos.append(Passo(rng.choice(fora), quando=r"o que vai ser", tipo="fora_do_tema"))
        passos.append(Passo(rng.choice(dentro), quando=r"mais alguma pizza", tipo="pergunta_negocio"))
        espera["desvios"] = 2
    elif persona == "muda_ideia":
        if rng.random() < 0.5 and len(pizzas) == 1 and len(p0["sab"]) == 1:
            novo = rng.choice([s for s in SABORES if s not in p0["sab"]])
            passos.append(Passo(f"Na verdade, eu não quero {p0['sab'][0]}, quero {novo}.", quando=r"mais alguma pizza",
                                tipo="correcao"))  # fmt: skip
            antigo = _descreve(p0)
            p0 = dict(p0, sab=[novo])
            pizzas = [p0]
            lista = _descreve(p0)
            espera["dados"] = [rx(f"{lista}, dá {reais(total)}"), rx_rua]
            espera["sem"] = [rx(f"confirmar: {antigo}")]
            meta["pizzas"] = [lista]
            meta["correcao"] = "sabor"
        else:
            end2, rx_rua2, _ = rng.choice([e for e in ENDERECOS if e[0] != end])
            respostas[r"t[áa] certinho"] = ["Não, você entendeu errado.", "Pode confirmar."]
            # a pergunta "o que você quer mudar, as pizzas ou o endereço?" cita "endereço": esta resposta vem antes
            respostas[r"o que voc[êe] quer mudar"] = f"O endereço. É {end2}."
            respostas[r"endere[çc]o|rua, o n[úu]mero"] = [f"{end}.", f"{end2}."]
            espera["dados"] = [rx(f"{lista}, dá {reais(total)}"), rx_rua2]
            espera["ultimo_endereco"] = rx_rua2
            meta["correcao"] = "endereco"
            meta["endereco"] = end2
    elif persona == "interrompe":
        passos.append(Passo("Pode confirmar, tá certo.", quando=r"confirmar", interromper=True, tipo="barge_in"))
    elif persona == "calado":
        alvo = rng.choice([r"endere[çc]o", r"o que vai ser", r"mais alguma pizza"])
        passos.append(Passo("", silencio=12, quando=alvo, tipo="silencio"))
        espera["no_reply"] = True
    elif persona == "idoso":
        passos.append(Passo("Como? Fala de novo, mais devagar, por favor.", quando=r"o que vai ser|endere[çc]o",
                            pausa=2.5, tipo="pede_repetir"))  # fmt: skip
    elif persona == "dita_dados":
        rua = end.split(",")[0]
        bairro = end.split(",")[-1].strip()
        num_errado, num_certo = rng.choice([("cento e vinte", "cento e trinta"), ("duzentos", "trezentos"),
                                            ("quarenta e cinco", "cinquenta e quatro")])  # fmt: skip
        dito = f"{rua}, número {num_errado}, não, desculpa, {num_certo}, {bairro}."
        respostas[r"endere[çc]o|rua, o n[úu]mero"] = dito
        certo.update(end=f"{rua}, número {num_certo}, {bairro}", num=rx(num_certo) + "|" + {
            "cento e trinta": "130", "trezentos": "300", "cinquenta e quatro": "54"}[num_certo])  # fmt: skip
        espera["dados"] = [rx(f"{lista}, dá {reais(total)}"), rx_rua]
        espera["dados_extra"] = [rx(num_certo) + "|" + {"cento e trinta": "130", "trezentos": "300",
                                                         "cinquenta e quatro": "54"}[num_certo]]  # fmt: skip
        espera["sem"] = [rx(f"{num_errado}, {bairro}")]
        meta["endereco"] = dito
    elif persona == "quer_humano":
        passos.append(Passo(rng.choice(HUMANO), quando=rng.choice([r"mais alguma pizza", r"endere[çc]o"]),
                            tipo="pede_humano"))  # fmt: skip
        espera = {"fim": FIM_HUMANO}
    elif persona == "desliga_cedo":
        alvo = rng.choice([r"o que vai ser", r"mais alguma pizza", r"endere[çc]o"])
        if rng.random() < 0.5:
            passos.append(Passo(rng.choice(DESISTE), quando=alvo, tipo="despede"))
            espera = {"fim": FIM_DESISTE}
        else:
            passos.append(Passo("", desligar=True, quando=alvo, tipo="desliga"))
            espera = {"fim": None, "desligou": True}
    if persona == "interrompe" and rng.random() < 0.5:
        passos.append(Passo(estilo(persona, f"Eu queria {pedido_falado}.", rng), quando=r"com quem eu falo|o que vai ser",
                            interromper=True, tipo="barge_in"))  # fmt: skip
    # 01/11 (ditado): o CEP depois do endereço, e a pessoa não confirma um endereço lido errado
    rd = _rng_dados(rng, "pizzaria", persona)
    c_cep, cep_dito = cep(rd)
    estado = {"errado": False}

    def bate(fala: str) -> bool:
        return bool(re.search(certo["rua"], fala, re.I) and re.search(certo["num"], fala, re.I))

    def confere_endereco(fala: str) -> str:
        return "Isso, tá certo." if bate(fala) else f"Não. É {certo['end']}."

    if meta.get("correcao") != "endereco":  # o muda_ideia do endereço segue o roteiro dele
        sim = respostas[r"t[áa] certinho"]

        def certinho(fala: str, sim=sim) -> str:
            lido = re.search(r"entregar na (.+?)\. T[áa] certinho", fala, re.I)
            estado["errado"] = bool(lido) and not bate(lido.group(1))
            return "Não, o endereço tá errado." if estado["errado"] else sim

        def mudar(fala: str) -> str:
            return f"O endereço. É {certo['end']}." if estado["errado"] else "Nada, tá certo, pode confirmar."

        respostas[r"t[áa] certinho"] = certinho
        respostas[r"o que voc[êe] quer mudar"] = mudar
    respostas[r"\bcep\b|e o resto"] = estilo(persona, cep_dito, rng) if persona != "hesitante" else cep_dito
    respostas = {**leituras(nome=(nome, f"{nome}."), endereco=confere_endereco, cep=(c_cep, cep_dito)), **respostas}
    espera["slot_cep"] = c_cep
    meta["cep"] = c_cep
    # A verdade de cada valor ditado, para a análise (resumo.json -> meta.verdade)
    meta["verdade"] = {"nome": nome, "endereco": certo["end"], "endereco_rua": certo["rua"], "endereco_numero": certo["num"],
                       "cep": c_cep}  # fmt: skip
    if meta.get("correcao") == "endereco":
        meta["verdade"].update(endereco=meta["endereco"], endereco_rua=espera["ultimo_endereco"])
    return _cenario("pizzaria", persona, passos, respostas, espera, meta, rng)


# ── agendamento ─────────────────────────────────────────────────────────────
def agendamento(persona: str, rng: random.Random) -> Cenario:
    nome = f"{rng.choice(NOMES)} {rng.choice(SOBRENOMES)}"
    primeiro = nome.split()[0]
    servico = rng.choice(list(SERVICOS))
    frases = SERVICOS[servico]
    dia = rng.choice(DIAS)
    hora_falada = rng.choice(list(HORAS))
    hora = HORAS[hora_falada]
    dia_falado = rng.choice([f"{dia.capitalize()}.", f"Na {dia}." if dia not in ("sábado",) else "No sábado.",
                             f"{dia.capitalize()}{'-feira' if dia not in ('sábado',) else ''}."])  # fmt: skip
    def confere(fala_agente: str) -> str:
        """O agente lê de volta o nome ouvido com dúvida: a pessoa confirma ou corrige (o nome que ela disse)."""
        lido = re.search(r"nome do paciente [ée] ([^?.,!]+)", fala_agente, re.I)
        dito = meta["nome"]
        return "Isso." if lido and _mesmo_nome(lido.group(1), dito.split()[0]) else f"Não, é {dito}."

    respostas = {
        CONFERE: confere,
        r"quer marcar uma consulta": estilo(persona, "Sim, quero marcar.", rng, "Sim."),
        r"nome do paciente|primeiro nome|n[ãa]o peguei o nome": estilo(persona, f"{nome}.", rng, f"{primeiro}."),
        r"precisa fazer|avalia[çc][ãa]o, limpeza|tratamento": estilo(persona, rng.choice(frases[:2]), rng, frases[2]),
        r"qual dia|pra qual dia|dia da semana|outro hor[áa]rio": estilo(persona, dia_falado, rng, f"{dia.capitalize()}."),
        r"qual fica melhor|algum desses|qual desses|n[ãa]o tenho": estilo(persona, hora_falada, rng),
        r"posso confirmar|sim ou n[ãa]o": "Pode confirmar." if persona != "monossilabico" else "Sim.",
        # linha ruim (modo sim/não do agente de agendamento): um horário de cada vez, com sim ou não; uma regex
        # por horário, porque o cliente responde a mesma pergunta no máximo duas vezes
        **{rf"às {h}, pode ser\?": ("Sim." if h == hora else "Não.")
           for h in ("nove horas", "dez e meia", "duas da tarde", "quatro da tarde")},
    }
    espera = {"fim": r"t[áa] marcado", "dados": [rx(f"Te espero {dia}, às {hora}")],
              "nome": primeiro}  # fmt: skip
    espera["dados"].append(rx(servico))
    passos: list[Passo] = []
    meta = {"nome": nome, "servico": servico, "dia": dia, "hora": hora}
    if persona == "tudo_junto":
        artigo = {"avaliação": "uma avaliação", "limpeza": "uma limpeza", "clareamento": "um clareamento",
                  "restauração": "uma restauração"}[servico]  # fmt: skip
        quando = hora_falada.rstrip(".").lower().replace("pode ser ", "")
        passos.append(Passo(f"Sim, quero marcar {artigo} pra {dia} {quando}, meu nome é {nome}.", turno=0,
                            tipo="tudo_junto"))  # fmt: skip
    elif persona == "chama_pelo_nome":
        ag = rng.choice(NOMES_AGENTE)
        passos.append(Passo(f"Oi {ag}, tudo bem? Quero marcar sim.", turno=0, tipo="chama_pelo_nome"))
        espera["sem"] = [rf"obrigad[oa],? {ag}\b", rf"pra {ag}\b"]
    elif persona == "fora_do_tema":
        dentro, fora = FORA_DO_TEMA["agendamento"]
        passos.append(Passo(rng.choice(fora), quando=r"precisa fazer", tipo="fora_do_tema"))
        passos.append(Passo(rng.choice(dentro), quando=r"qual dia", tipo="pergunta_negocio"))
        espera["desvios"] = 2
    elif persona == "muda_ideia":
        dia2 = rng.choice([d for d in DIAS if d != dia])
        respostas[r"posso confirmar|sim ou n[ãa]o"] = [f"Na verdade, prefiro {dia2}.", "Pode confirmar."]
        espera["dados"] = [rx(f"Te espero {dia2}, às {hora}"), rx(servico)]
        meta["correcao"] = "dia"
        meta["dia"] = dia2
    elif persona == "interrompe":
        passos.append(Passo(hora_falada, quando=r"eu tenho", interromper=True, tipo="barge_in"))
    elif persona == "calado":
        passos.append(Passo("", silencio=12, quando=rng.choice([r"qual dia|dia da semana",
                                                                 r"precisa fazer|avalia[çc][ãa]o, limpeza"]),
                            tipo="silencio"))  # fmt: skip
        espera["no_reply"] = True
    elif persona == "idoso":
        passos.append(Passo("Hein? Não ouvi, fala de novo, por favor.", quando=r"precisa fazer", pausa=2.5,
                            tipo="pede_repetir"))  # fmt: skip
    elif persona == "dita_dados":
        soletra = {"Thaís": "Thaís, com agá depois do tê e acento no i", "Kelly": "Kelly, com ká e dois eles no final",
                   "Wellington": "Wellington, com dáblio e dois eles"}  # fmt: skip
        primeiro = rng.choice(list(soletra))
        nome = f"{primeiro} {rng.choice(SOBRENOMES)}"
        respostas[r"nome do paciente|primeiro nome|n[ãa]o peguei o nome"] = f"{soletra[primeiro]}. {nome}."
        espera["nome"] = primeiro
        meta["nome"] = nome
    elif persona == "quer_humano":
        passos.append(Passo(rng.choice(HUMANO), quando=rng.choice([r"qual dia", r"precisa fazer"]), tipo="pede_humano"))
        espera = {"fim": FIM_HUMANO}
    elif persona == "desliga_cedo":
        alvo = rng.choice([r"qual dia", r"precisa fazer", r"qual fica melhor"])
        if rng.random() < 0.5:
            passos.append(Passo(rng.choice(DESISTE), quando=alvo, tipo="despede"))
            espera = {"fim": FIM_DESISTE}
        else:
            passos.append(Passo("", desligar=True, quando=alvo, tipo="desliga"))
            espera = {"fim": None, "desligou": True}
    if persona == "monossilabico":
        respostas[r"nome do paciente|primeiro nome|n[ãa]o peguei o nome"] = f"{primeiro}."
        respostas[r"qual fica melhor|algum desses|qual desses|n[ãa]o tenho"] = hora_falada.replace("Às ", "").capitalize()
    # 01/11 (ditado): o telefone depois do nome (dita_dados: em duas partes, com uma pausa longa entre os blocos)
    rd = _rng_dados(rng, "agendamento", persona)
    tel, tel_dito = telefone(rd, em_partes=persona == "dita_dados")
    respostas[r"telefone|e o resto"] = tel_dito
    respostas = {**leituras(nome=(meta["nome"], f"{meta['nome']}."), telefone=(tel, tel_dito.replace(" ~~", ","))),
                 **respostas}  # fmt: skip
    espera["slot_phone"] = tel
    meta["telefone"] = tel
    meta["verdade"] = {"nome": meta["nome"], "phone": tel}
    return _cenario("agendamento", persona, passos, respostas, espera, meta, rng)


# ── URA ─────────────────────────────────────────────────────────────────────
MOTIVOS = {
    "financeiro": ["Preciso da segunda via da minha fatura.", "Quero pagar uma conta atrasada.",
                   "Veio uma cobrança errada no meu boleto."],
    "suporte": ["Minha internet tá sem sinal.", "A internet tá caindo toda hora.", "O wi-fi aqui não funciona."],
    "vendas": ["Quero contratar um plano de internet.", "Queria mudar pra um plano mais rápido."],
    "cancelamento": ["Quero cancelar minha internet.", "Quero cancelar o serviço."],
}  # fmt: skip
MOTIVO_CURTO = {"financeiro": "Fatura.", "suporte": "Internet.", "vendas": "Plano novo.", "cancelamento": "Cancelar."}
MENU_URA = {"financeiro": "É conta e pagamento.", "suporte": "É problema na internet.", "vendas": "Contratar um plano.",
            "cancelamento": "Quero cancelar."}  # fmt: skip


def _cpf_falado(cpf: str) -> str:
    d = [_U[int(c)] for c in cpf if c.isdigit()]
    return f"{' '.join(d[0:3])}, {' '.join(d[3:6])}, {' '.join(d[6:9])}, {' '.join(d[9:11])}".capitalize() + "."


def ura(persona: str, rng: random.Random) -> Cenario:
    time_ = rng.choice(["financeiro", "financeiro", "suporte", "suporte", "vendas", "cancelamento"])
    motivo = rng.choice(MOTIVOS[time_])
    cpf = rng.choice(CPFS)
    reiniciou = rng.random() < 0.5
    def confere(fala_agente: str) -> str:
        """O agente lê de volta o CPF ouvido com dúvida: a pessoa confere os números e confirma ou dita de novo."""
        bate = re.sub(r"\D", "", cpf) in _digitos(fala_agente)
        return "Isso, está certo." if bate else f"Não. É {_cpf_falado(cpf).lower()}"

    respostas = {
        CONFERE: confere,
        r"cpf": estilo(persona, _cpf_falado(cpf), rng),
        r"reiniciar o modem": estilo(persona, "Já, já reiniciei e nada." if reiniciou else "Não, ainda não tentei.", rng,
                                     "Já." if reiniciou else "Não."),
        r"conta e pagamento, problema na internet ou contratar": MENU_URA[time_],
        r"o que voc[êe] precisa": motivo,  # a saudação de novo (o guard voltou ao começo)
    }
    fim = {"financeiro": r"pro financeiro", "vendas": r"time de vendas", "cancelamento": r"reten[çc][ãa]o",
           "suporte": r"suporte t[ée]cnico" if reiniciou else r"tomada"}[time_]  # fmt: skip
    espera: dict = {"fim": fim}
    if time_ == "financeiro":
        espera["slot_cpf"] = re.sub(r"\D", "", cpf)
    passos = [Passo(estilo(persona, motivo, rng, MOTIVO_CURTO[time_]), turno=0, tipo="motivo")]
    meta = {"time": time_, "motivo": motivo, "reiniciou": reiniciou}
    if persona == "tudo_junto":
        if time_ == "suporte":
            passos = [Passo(f"{motivo.rstrip('.')} e eu já reiniciei o modem duas vezes.", turno=0, tipo="tudo_junto")]
            respostas[r"reiniciar o modem"] = "Já, já reiniciei."
            espera["fim"] = r"suporte t[ée]cnico"
        elif time_ == "financeiro":
            passos = [Passo(f"{motivo.rstrip('.')}, meu CPF é {_cpf_falado(cpf).lower()}", turno=0, tipo="tudo_junto")]
        else:
            passos = [Passo(f"Bom dia, tudo bem? {motivo} Hoje ainda, se der.", turno=0, tipo="tudo_junto")]
    elif persona == "chama_pelo_nome":
        passos = [Passo(f"Oi, tudo bem? {motivo}", turno=0, tipo="chama_pelo_nome")]
    elif persona == "fora_do_tema":
        dentro, fora = FORA_DO_TEMA["ura"]
        passos = [Passo(rng.choice(fora), turno=0, tipo="fora_do_tema"), Passo(motivo, turno=1, tipo="motivo")]
        espera["desvios"] = 1
    elif persona == "muda_ideia":
        if time_ != "financeiro":
            time_ = "financeiro"
            espera = {"fim": r"pro financeiro", "slot_cpf": re.sub(r"\D", "", cpf)}
        passos = [Passo("Minha internet tá... não, na verdade é a fatura, veio com um valor errado.", turno=0,
                        tipo="correcao")]  # fmt: skip
        meta.update(time="financeiro", correcao="motivo")
    elif persona == "interrompe":
        passos[0].interromper = True
        passos[0].quando = r"ligou pra"
        passos[0].turno = None
        passos[0].tipo = "barge_in"
    elif persona == "calado":
        passos.insert(0, Passo("", silencio=12, turno=0, tipo="silencio"))
        passos[1].turno = 0
        espera["no_reply"] = True
    elif persona == "idoso":
        passos[0].pausa = 3.0
        passos.insert(0, Passo("Alô? Alô? Quem tá falando?", turno=0, tipo="pede_repetir"))
        passos[1].turno = 1
    elif persona == "dita_dados" and time_ == "financeiro":
        d = [_U[int(c)] for c in cpf if c.isdigit()]
        errado = _U[(int(cpf[4]) + 1) % 10]
        dito = (f"{' '.join(d[0:3])}, {d[3]} {errado}... não, peraí, {' '.join(d[3:6])}, {' '.join(d[6:9])}, "
                f"{' '.join(d[9:11])}").capitalize() + "."
        respostas[r"cpf"] = dito
    elif persona == "dita_dados":
        pass  # sem dado a ditar: só o motivo
    elif persona == "quer_humano":
        passos = [Passo(rng.choice(HUMANO), turno=0, tipo="pede_humano")]
        espera = {"fim": FIM_HUMANO}
    elif persona == "desliga_cedo":
        if rng.random() < 0.5:
            passos.append(Passo(rng.choice(DESISTE), quando=r"cpf|modem|desculpa", turno=None, tipo="despede"))
            espera = {"fim": FIM_DESISTE + "|" + fim}
        else:
            passos.append(Passo("", desligar=True, quando=r"cpf|modem|desculpa", tipo="desliga"))
            espera = {"fim": None, "desligou": True}
    # 01/11 (ditado): o motor lê o CPF de volta e pede o resto; o teclado, quando o roteiro oferece (TECLADO=1)
    digitos = re.sub(r"\D", "", cpf)
    meta["verdade"] = {"cpf": digitos} if espera.get("slot_cpf") else {}
    respostas = {r"digit[ae]r? .*teclado": f"DTMF:{digitos}",
                 **leituras(cpf=(digitos, _cpf_falado(cpf).lower())), r"e o resto": _cpf_falado(cpf),
                 **respostas}  # fmt: skip
    return _cenario("ura", persona, passos, respostas, espera, meta, rng)


# ── segunda via ─────────────────────────────────────────────────────────────
def segunda_via(persona: str, rng: random.Random) -> Cenario:
    email, ditado = rng.choice(EMAILS)
    falado = email.replace("@", " arroba ").replace(".", " ponto ")
    pedido = rng.choice(["Quero a segunda via do boleto.", "Preciso de uma cópia da minha fatura.",
                         "Segunda via, por favor.", "Meu boleto venceu, preciso de outro."])  # fmt: skip
    def confere(fala_agente: str, falado=falado, ditado=ditado) -> str:
        """Como a pessoa faz: ouve o e-mail lido de volta; se bate, confirma; se não, dita de novo."""
        lido = re.search(r"anotei (.+?)\. est[áa] certo", fala_agente, re.I)
        if lido and _canonico(lido.group(1)) == _canonico(falado):
            return "Isso, está certo."
        return f"Não, é {ditado}."

    respostas = {
        r"anotei .+ est[áa] certo": confere,
        r"quer que eu mande": "Sim, pode mandar.",
        r"qual e-?mail|repetir devagar|pegar o e-?mail": estilo(persona, ditado.capitalize() + ".", rng),
        r"mais alguma coisa": estilo(persona, "Não, só isso, obrigado.", rng, "Não."),
        r"em que posso": pedido,
    }
    # O agente pode ler o "_" como "underline"
    espera: dict = {"fim": r"mandei pra|aplicativo", "dados": [rx(falado).replace("_", r"(?:_|\s*underline\s*)")], "email": email}
    passos = [Passo(estilo(persona, pedido, rng, "Segunda via."), turno=0, tipo="pedido")]
    meta = {"email": email}
    if persona == "tudo_junto":
        passos = [Passo(f"Oi, quero a segunda via do boleto, pode mandar pro {ditado}.", turno=0, tipo="tudo_junto")]
    elif persona == "chama_pelo_nome":
        ag = rng.choice(NOMES_AGENTE)
        passos = [Passo(f"Oi {ag}, tudo bem? {pedido}", turno=0, tipo="chama_pelo_nome")]
    elif persona == "fora_do_tema":
        dentro, fora = FORA_DO_TEMA["segunda_via"]
        passos = [Passo(rng.choice(fora), turno=0, tipo="fora_do_tema"),
                  Passo(rng.choice(dentro), turno=1, tipo="pergunta_negocio"), Passo(pedido, turno=2, tipo="pedido")]
        espera["desvios"] = 2
    elif persona == "muda_ideia":
        email2, ditado2 = rng.choice([e for e in EMAILS if e[0] != email])
        passos.append(Passo(f"Não, você entendeu errado, o e-mail é {ditado2}.", quando=r"mandei pra", tipo="correcao"))
        respostas[r"mais alguma coisa"] = "Não, só isso."
        espera["dados"] = [rx(email2.replace("@", " arroba ").replace(".", " ponto "))]
        espera["dados_alternativa"] = True  # a correção pode vir como "Só corrigindo" ou um novo "mandei pra"
        meta.update(correcao="email", email=email2)
    elif persona == "interrompe":
        passos.append(Passo("Não, só isso, obrigado.", quando=r"mandei pra", interromper=True, tipo="barge_in"))
    elif persona == "calado":
        passos.append(Passo("", silencio=12, quando=r"qual e-?mail", tipo="silencio"))
        espera["no_reply"] = True
    elif persona == "idoso":
        passos.append(Passo("Como? Pra onde? Fala de novo.", quando=r"qual e-?mail", pausa=2.5, tipo="pede_repetir"))
    elif persona == "dita_dados":
        user = email.split("@")[0]
        letra = user[0]
        dito = (f"{ditado.split(' arroba ')[0]}, {user[:1]} de {_letra(letra)}, arroba "
                f"{ditado.split(' arroba ')[1]}, não, espera, {ditado}")
        respostas[r"qual e-?mail|repetir devagar|pegar o e-?mail"] = dito.capitalize() + "."
    elif persona == "quer_humano":
        passos.append(Passo(rng.choice(HUMANO), quando=r"qual e-?mail|quer que eu mande", tipo="pede_humano"))
        espera = {"fim": FIM_HUMANO}
    elif persona == "desliga_cedo":
        if rng.random() < 0.5:
            passos.append(Passo(rng.choice(DESISTE), quando=r"qual e-?mail|quer que eu mande", tipo="despede"))
            espera = {"fim": FIM_DESISTE}
        else:
            passos.append(Passo("", desligar=True, quando=r"qual e-?mail|quer que eu mande", tipo="desliga"))
            espera = {"fim": None, "desligou": True}
    # 01/11 (ditado): a data de nascimento antes do e-mail; o motor lê de volta o e-mail e a data
    rd = _rng_dados(rng, "segunda_via", persona)
    ymd, data_dita = nascimento(rd)
    respostas[r"data de nascimento"] = estilo(persona, data_dita, rng) if persona != "hesitante" else data_dita
    email_final = meta.get("email", email)
    respostas = {**leituras(email=(email_final.replace("@", " arroba ").replace(".", " ponto "), ditado), data=(ymd, data_dita)),
                 **respostas}  # fmt: skip
    espera["slot_data"] = "%04d-%02d-%02d" % ymd
    meta["nascimento"] = espera["slot_data"]
    meta["verdade"] = {"email": email_final, "data": espera["slot_data"]}
    return _cenario("segunda_via", persona, passos, respostas, espera, meta, rng)


def _letra(c: str) -> str:
    return {"l": "laranja", "a": "abacaxi", "p": "pato", "m": "macaco", "j": "jacaré", "c": "casa", "b": "bola"}.get(
        c, "casa")


def _rng_dados(rng: random.Random, agente: str, persona: str) -> random.Random:
    """Os dados novos (01/11) saem de um sorteio à parte: o da ligação (o nível, o estilo) fica como era."""
    return random.Random(f"dados/{agente}/{persona}/{rng.getstate()[1][0]}")


def _cenario(agente, persona, passos, respostas, espera, meta, rng) -> Cenario:
    nivel = _nivel(persona, rng)
    c = Cenario(agente, f"{persona}", f"{agente} · {persona}", passos, nivel=nivel, respostas=respostas,
                espera=espera, modo="objetivo", modelo_stt="real", meta=dict(meta, persona=persona))  # fmt: skip
    textos = {p.fala for p in passos} | {v for vs in respostas.values() for v in (vs if isinstance(vs, list) else [vs])}
    c.simples = {t: SIMPLES[t] for t in textos if t in SIMPLES}
    if persona == "hesitante":
        c.hesita = 0.85
    elif persona == "cooperativo":
        c.hesita = 0.1
    elif persona == "idoso":
        c.hesita = 0.5
        c.pausa_resposta = 2.0
        for p in c.passos:
            p.pausa = p.pausa or 2.0
    if persona == "interrompe":
        c.ms_por_char = 40  # o agente fala por tempo bastante para ser interrompido
        c.atraso_barge = 0.5
    return c


GERADORES = {"pizzaria": pizzaria, "agendamento": agendamento, "ura": ura, "segunda_via": segunda_via}


def gerar(sementes=range(4), agentes=AGENTES, personas=PERSONAS) -> list[Cenario]:
    out = []
    for agente in agentes:
        for persona in personas:
            for s in sementes:
                rng = random.Random(f"{agente}/{persona}/{s}")
                c = GERADORES[agente](persona, rng)
                c.nome = f"{persona}__s{s}"
                c.meta["semente"] = s
                c.descricao = f"{persona} (semente {s}, {c.nivel})"
                out.append(c)
    return out


if __name__ == "__main__":
    import sys

    for c in gerar(range(int(sys.argv[1]) if len(sys.argv) > 1 else 1)):
        print(f"{c.agente}/{c.nome} [{c.nivel}] passos={[(p.fala[:40], p.quando, p.turno) for p in c.passos]}")
        print(f"   espera={c.espera}")
