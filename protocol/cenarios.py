"""Os cenários da bateria: 4 por agente, todos com fala espontânea (hesitação, repetição, recomeço).

- espontaneo: controle, ligação limpa
- divaga_fora_do_tema: o cliente divaga e faz perguntas fora do tema e fora do roteiro (ruído moderado)
- ruido_forte: o fluxo principal com ruído forte (muitas palavras trocadas, cortes, conversa ao fundo)
- um caso difícil por agente (mudança de ideia, barge-in, valores inválidos, dados ditados), com
  transcrições com erros de STT escritas à mão (erros típicos de reconhecimento, sem dados de clientes)

``espera`` diz o que validar:
- fim: regex que precisa aparecer numa fala do agente (o fim certo da ligação)
- dados: regex que precisam aparecer nas falas do agente (o pedido, o horário, o e-mail)
- sem: regex que não podem aparecer (o erro que o cenário provoca)
- guidance: o que o motor precisa ter detectado (drifting, off_topic, unclear)
- ia: palavras das perguntas fora do roteiro que, com a IA conectada, precisam de resposta dela
"""

from __future__ import annotations

from cliente import Cenario, Passo

ENDERECO = "Rua das Flores, número cento e vinte, Jardim América."

PIZZARIA = [
    Cenario(
        "pizzaria", "espontaneo", "Controle: pedido direto, fala espontânea, ligação limpa",
        [Passo("Oi, aqui é o Marcos."), Passo("Eu queria uma pizza grande de calabresa."), Passo("Não, só isso."),
         Passo(ENDERECO), Passo("Pode confirmar.")],
        respostas={r"tamanho": "Grande.", r"sabor": "Calabresa.", r"seu nome": "Marcos.", r"certinho": "Pode confirmar."},
        espera={"fim": r"pedido feito", "dados": [r"uma grande de calabresa, dá cinquenta e nove reais", r"Flores"]},
    ),
    Cenario(
        "pizzaria", "divaga_fora_do_tema", "Divaga, pergunta fora do tema (celular) e fora do roteiro (borda)",
        [Passo("Oi, é a Juliana."),
         Passo("Nossa, hoje o dia tá muito corrido, eu fui no mercado de manhã, o trânsito tava horrível e ainda "
               "choveu bastante aqui no bairro, nem te conto como foi."),
         Passo("Vocês vendem celular?"),
         Passo("Uma média de margherita."),
         Passo("Vocês têm borda recheada?"),
         Passo("Não, só isso."), Passo(ENDERECO), Passo("Pode sim.")],
        nivel="ruido",
        respostas={r"tamanho": "Média.", r"sabor": "Margherita.", r"seu nome": "Juliana.", r"certinho": "Pode sim."},
        espera={"fim": r"pedido feito", "dados": [r"uma média de margherita, dá quarenta e nove reais", r"Flores"],
                "guidance": ["drifting"], "ia": ["celular"]},
    ),
    Cenario(
        "pizzaria", "ruido_forte", "Pedido com ruído forte a ligação toda",
        [Passo("Oi, aqui é o Marcos."), Passo("Eu queria uma pizza grande de calabresa."), Passo("Não, só isso."),
         Passo(ENDERECO), Passo("Pode confirmar.")],
        nivel="forte",
        respostas={r"tamanho": "Grande.", r"sabor": "Calabresa.", r"seu nome": "Marcos.", r"certinho": "Pode confirmar."},
        espera={"fim": r"pedido feito", "dados": [r"uma grande de calabresa, dá cinquenta e nove reais", r"Flores"]},
    ),
    Cenario(
        "pizzaria", "muda_interrompe", "Erros reais de STT, muda de ideia, interrompe o agente e corrige o endereço",
        [Passo("Pedro."),
         Passo("Quero uma pizza grande de calabresa.", rapida="quero uma pitsa grandidica lapresa",
               precisa="Quero uma pitiça grande dica a labreza."),
         Passo("Na verdade, eu não quero calabresa, quero quatro queijos.",
               rapida="na verdade eu não quero carabeça quero quatro queixos",
               precisa="Na verdade, eu não quero calabresa, quero quatro queijos."),
         Passo("Só isso, só isso.", interromper=True),
         Passo("Avenida Goiás, mil e duzentos, Centro.", rapida="avenida goiás mil e", precisa="Avenida Goiás, mil e"),
         Passo("Avenida Goiás, número mil e duzentos, Centro."),
         Passo("Pode confirmar.")],
        nivel="ruido",
        respostas={r"tamanho": "Grande.", r"sabor": "Quatro queijos.", r"seu nome": "Pedro.", r"certinho": "Pode confirmar."},
        espera={"fim": r"pedido feito", "dados": [r"uma grande de quatro queijos, dá cinquenta e nove reais[^?]*mil e duzentos"],
                "sem": [r"calabresa[^.?]*certinho"]},
    ),
]  # fmt: skip

AGENDAMENTO = [
    Cenario(
        "agendamento", "espontaneo", "Controle: marca uma limpeza, fala espontânea",
        [Passo("Sim, quero marcar."), Passo("Ana Paula Souza."), Passo("Uma limpeza."), Passo("Quinta-feira."),
         Passo("Às dez."), Passo("Pode confirmar.")],
        respostas={r"nome do paciente": "Ana Paula Souza.", r"precisa fazer": "Uma limpeza.", r"qual dia": "Quinta-feira.",
                   r"qual fica melhor|algum desses": "Às dez.", r"posso confirmar": "Pode confirmar."},
        espera={"fim": r"t[áa] marcado", "dados": [r"limpeza", r"quinta", r"dez e meia"]},
    ),
    Cenario(
        "agendamento", "divaga_fora_do_tema", "Divaga, pergunta do convênio (roteiro) e uma fora do roteiro (filho)",
        [Passo("Quero sim."), Passo("Carlos Eduardo."),
         Passo("Então, faz muito tempo que eu não vou no dentista, da última vez foi lá em Brasília quando eu "
               "ainda morava com os meus pais, nossa, já faz uns cinco anos."),
         Passo("Vocês aceitam Amil?"),
         Passo("Posso levar meu filho junto na consulta?"),
         Passo("Tô com dor de dente."), Passo("Sexta."), Passo("De manhã."), Passo("Pode.")],
        nivel="ruido",
        respostas={r"nome do paciente": "Carlos Eduardo.", r"qual dia": "Sexta.", r"qual fica melhor|algum desses": "De manhã."},
        espera={"fim": r"t[áa] marcado", "dados": [r"avalia[çc][ãa]o", r"sexta", r"nove"], "guidance": ["drifting"],
                "ia": ["filho"]},
    ),
    Cenario(
        "agendamento", "ruido_forte", "Marca uma limpeza com ruído forte",
        [Passo("Sim, quero marcar."), Passo("Ana Paula Souza."), Passo("Uma limpeza."), Passo("Quinta-feira."),
         Passo("Às dez."), Passo("Pode confirmar.")],
        nivel="forte",
        respostas={r"nome do paciente": "Ana Paula Souza.", r"precisa fazer": "Uma limpeza.", r"qual dia": "Quinta-feira.",
                   r"qual fica melhor|algum desses": "Às dez.", r"posso confirmar": "Pode confirmar."},
        espera={"fim": r"t[áa] marcado", "dados": [r"limpeza", r"quinta", r"dez e meia"]},
    ),
    Cenario(
        "agendamento", "dia_hora_invalidos", "Pede domingo e um horário ocupado, recusa e troca o dia",
        [Passo("Sim."), Passo("Fernanda Lima."),
         Passo("Clareamento.", rapida="claramente", precisa="Clareamento."),
         Passo("Domingo."), Passo("Então segunda."),
         Passo("Às três da tarde."), Passo("Às quatro então."), Passo("Não, prefiro outro dia."),
         Passo("Terça.", rapida="té essa", precisa="Terça."), Passo("Às nove."), Passo("Isso, pode confirmar.")],
        nivel="ruido",
        respostas={r"nome do paciente": "Fernanda Lima.", r"precisa fazer": "Clareamento."},
        espera={"fim": r"t[áa] marcado", "dados": [r"clareamento", r"ter[çc]a", r"nove"],
                "sem": [r"domingo, às"]},
    ),
]  # fmt: skip

CPF = "Um dois três, quatro cinco seis, sete oito nove, zero nove."

URA = [
    Cenario(
        "ura", "espontaneo", "Controle: segunda via da fatura, informa o CPF",
        [Passo("Preciso da segunda via da minha fatura."), Passo(CPF)],
        respostas={r"cpf": CPF, r"internet ou": "É problema na internet.", r"reiniciar o modem": "Não, ainda não tentei."},
        espera={"fim": r"financeiro"},
    ),
    Cenario(
        "ura", "divaga_fora_do_tema", "Divaga, pergunta fora do tema (loja), depois problema na internet",
        [Passo("Bom dia, tudo bem? Nossa, hoje tá um calor danado aqui em Goiânia, eu saí cedo pra levar as "
               "crianças na escola e voltei todo suado, nem tomei café ainda."),
         Passo("Vocês têm loja física aqui em Goiânia?"),
         Passo("Minha internet tá sem sinal desde ontem."), Passo("Já, já reiniciei e nada.")],
        nivel="ruido",
        respostas={r"internet ou": "É problema na internet.", r"reiniciar o modem": "Já, já reiniciei e nada."},
        espera={"fim": r"suporte", "guidance": ["drifting"], "ia": ["loja"]},
    ),
    Cenario(
        "ura", "ruido_forte", "Internet lenta, ligando de um lugar muito barulhento",
        [Passo("A minha internet tá muito lenta."), Passo("Não, ainda não tentei.")],
        nivel="forte",
        respostas={r"cpf": CPF, r"internet ou": "É problema na internet.", r"reiniciar o modem": "Não, ainda não tentei."},
        espera={"fim": r"tomada|trinta segundos"},
    ),
    Cenario(
        "ura", "cpf_com_cortes", "Fatura atrasada; o CPF chega cortado e com dígitos trocados",
        [Passo("Quero pagar uma fatura atrasada.", rapida="quero pagar uma fartura atrasada"),
         Passo(CPF, rapida="um dos três quatro cinco seis sete", precisa="Um, dois, três, quatro, cinco, seis, sete."),
         Passo(CPF, nivel="limpo")],
        nivel="ruido",
        respostas={r"cpf": CPF, r"internet ou": "É problema na internet.", r"reiniciar o modem": "Não, ainda não tentei."},
        espera={"fim": r"financeiro"},
    ),
]  # fmt: skip

EMAIL = "lucas ponto silva arroba gmail ponto com"

SEGUNDA_VIA = [
    Cenario(
        "segunda_via", "espontaneo", "Controle: pede a segunda via e dita o e-mail",
        [Passo("Quero a segunda via do boleto."), Passo(EMAIL), Passo("Não, só isso, obrigado.")],
        respostas={r"quer que eu mande": "Sim, pode mandar.", r"qual e-?mail": EMAIL},
        espera={"fim": r"mandei pra", "dados": [r"lucas ponto silva arroba gmail ponto com"]},
    ),
    Cenario(
        "segunda_via", "divaga_fora_do_tema", "Divaga, pergunta do tempo e de um valor errado no boleto",
        [Passo("Oi Rafael, tudo bem? Então, eu tava organizando as contas aqui de casa, minha esposa pediu pra "
               "eu ver umas coisas do banco e acabei lembrando de ligar pra vocês."),
         Passo("Qual a previsão do tempo pra amanhã?"),
         Passo("Meu boleto veio com um valor errado, o que eu faço?"),
         Passo("Sim, pode mandar."), Passo(EMAIL), Passo("Não, era só isso.")],
        nivel="ruido",
        respostas={r"quer que eu mande": "Sim, pode mandar.", r"qual e-?mail": EMAIL},
        espera={"fim": r"mandei pra", "dados": [r"lucas ponto silva arroba gmail ponto com"],
                "guidance": ["drifting"], "ia": ["valor errado", "tempo"]},
    ),
    Cenario(
        "segunda_via", "ruido_forte", "Pede a segunda via com ruído forte",
        [Passo("Quero a segunda via do boleto."), Passo(EMAIL), Passo("Não, só isso, obrigado.")],
        nivel="forte",
        respostas={r"quer que eu mande": "Sim, pode mandar.", r"qual e-?mail": EMAIL},
        espera={"fim": r"mandei pra", "dados": [r"lucas ponto silva arroba gmail ponto com"]},
    ),
    Cenario(
        "segunda_via", "email_dificil", "E-mail difícil: o rápido erra, o preciso acerta só em parte",
        [Passo("Segunda via, por favor."),
         Passo("maria eduarda underline costa arroba hotmail ponto com ponto br",
               rapida="maria eduarda ander laine costa a roba rotmail pronto com ponto",
               precisa="Maria Eduarda underline Costa arroba hotmail ponto com ponto br."),
         Passo("Não, obrigada, tchau.")],
        nivel="ruido",
        respostas={r"qual e-?mail": "maria eduarda underline costa arroba hotmail ponto com ponto br"},
        espera={"fim": r"mandei pra|aplicativo", "dados": [r"maria.*costa arroba hotmail ponto com ponto br"]},
    ),
]  # fmt: skip

# Estresse: o cliente fica calado depois de uma pergunta (o motor precisa perguntar se ele ainda está lá) e
# responde o resto com ruído forte
ESTRESSE = [
    Cenario(
        "pizzaria", "calado_ruido_forte", "Fica calado depois da saudação, depois pede com ruído forte",
        [Passo("Oi, aqui é o Marcos."), Passo("", silencio=14), Passo("Eu queria uma pizza grande de calabresa."),
         Passo("Não, só isso."), Passo(ENDERECO), Passo("Pode confirmar.")],
        nivel="forte",
        respostas={r"tamanho": "Grande.", r"sabor": "Calabresa.", r"seu nome": "Marcos.", r"certinho": "Pode confirmar."},
        espera={"fim": r"pedido feito", "dados": [r"grande de calabresa"], "no_reply": True},
    ),
    Cenario(
        "agendamento", "calado_ruido_forte", "Diz que quer marcar e fica calado na pergunta seguinte, depois marca com ruído forte",
        [Passo("Sim, quero marcar."), Passo("", silencio=14), Passo("Ana Paula Souza."), Passo("Uma limpeza."),
         Passo("Quinta-feira."), Passo("Às dez."), Passo("Pode confirmar.")],
        nivel="forte",
        respostas={r"nome do paciente": "Ana Paula Souza.", r"precisa fazer": "Uma limpeza.", r"qual dia": "Quinta-feira.",
                   r"qual fica melhor|algum desses": "Às dez.", r"posso confirmar": "Pode confirmar."},
        espera={"fim": r"t[áa] marcado", "dados": [r"limpeza", r"quinta"], "no_reply": True},
    ),
    Cenario(
        "ura", "calado_ruido_forte", "Fica calado na saudação da URA, depois fala com ruído forte",
        [Passo("", silencio=14), Passo("Preciso da segunda via da minha fatura."), Passo(CPF)],
        nivel="forte",
        respostas={r"cpf": CPF, r"internet ou": "É conta e pagamento."},
        espera={"fim": r"financeiro", "no_reply": True},
    ),
    Cenario(
        "segunda_via", "calado_ruido_forte", "Fica calado quando pedem o e-mail, depois dita com ruído forte",
        [Passo("Quero a segunda via do boleto."), Passo("", silencio=14), Passo(EMAIL), Passo("Não, só isso, obrigado.")],
        nivel="forte",
        respostas={r"quer que eu mande": "Sim, pode mandar.", r"qual e-?mail": EMAIL},
        espera={"fim": r"mandei pra|aplicativo", "no_reply": True},
    ),
]  # fmt: skip

TODOS = PIZZARIA + AGENDAMENTO + URA + SEGUNDA_VIA + ESTRESSE
