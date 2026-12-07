# demos.json

Gravado em 07/12/2026 contra a API de produção (voice-api.live.ermis.ai, versão 0.5.4), a partir do pod Turin (CPU).
Um objeto por demo; a chave é o nome do arquivo (`NOME.mp3` nesta pasta). Os campos antigos continuam.

## Arquivos e o que a página deve usar
| Demo | Profile | Voz | Uso na página |
|---|---|---|---|
| `pizzaria-balanced` | balanced | Pro | demo principal: pedido de pizza |
| `segunda_via-balanced` | balanced | Pro | demo principal: segunda via de boleto (CPF e e-mail ditados) |
| `pizzaria-interrupcao` | balanced | Pro | exemplo de barge-in (cliente corrige o sabor no meio da leitura do pedido) |
| `pizzaria-latency` | latency | Flash | comparação "mesma chamada, dois perfis" com `pizzaria-balanced` |
| `segunda_via-latency` | latency | Flash | idem, com `segunda_via-balanced` |

Os nomes antigos `*-accuracy` deixaram de existir (a chave `-accuracy` não está mais no JSON): troque para `*-balanced`.

## Demo
`scenario`, `profile`, `agent_voice` (Clara no pedido de pizza, Hugo na segunda via), `duration_s`, `bin_s` (0,04),
`peaks` (`caller`/`agent`, 0..1 por bin), `segments[]`, `priority` (transcription_priority enviado),
`tts` (`{"tier": "pro" | "adaptive", "verified": false}`) e `note` (texto livre).
Voz Pro: os demos balanced foram pedidos com `profile: balanced` + `transcription_priority: "accuracy"`, o que
faz a API usar o modelo da voz Pro sempre. O modelo não aparece em nenhum evento ou métrica pública (`verified: false`).
Os demos `latency` usam a voz Flash. As vozes dos clientes simulados também são vozes Ermis.

## Segmento (`channel` = `caller` | `agent`)
Comum: `id`, `text`, `start`, `end` (s na linha do tempo).
- caller: `asr` (o que o Ermis transcreveu), `asr_revised` (se a leitura precisa mudou), `barge_in: true` (começou a
  falar por cima do agente).
- agent: `intent` (a intenção do cliente que casou), `latency_s` (fim da fala do cliente até o primeiro áudio),
  `debug`, e:
  - `decide`: `null` na saudação; senão `{intent, ermis_intent, action, complexity, confidence, answer, extracted,
    source, slots}`. `source`: `intent` (o roteiro do cliente respondeu a partir da intenção, sem LLM), `script`
    (o próprio Ermis respondeu), `llm` (nenhuma intenção casou: onde o cliente chamaria a sua IA; no demo é só a
    despedida). `action` (`respond`/`escalate`) é a recomendação do Ermis.
    `slots`: `{nome: {value, status, by, revised?}}`; `by` = `ermis` (endereço, CPF, e-mail) ou `script`
    (tamanho e sabor, lidos por regex no roteiro do demo). `value` de sabor pode ser lista (meio a meio).
  - `interrupted` (só se o agente foi cortado): `{at, played_s, total_s, played_ratio}`. `at` = segundo da chamada
    em que parou; `played_ratio` = fração da fala que chegou a tocar. O `end` do segmento é `at`.

## Observações para a página
- Em `pizzaria-interrupcao`, o agente (r1) foi cortado com 48% da leitura tocada (6,05 s de 12,53 s) e a resposta
  seguinte (r2) já traz `sabor = quatro queijos`.
- `segunda_via-balanced`: o CPF fictício 123.456.789-00 tem `status: invalid` (dígitos verificadores) e o e-mail saiu mal
  transcrito no ASR ("podemandarparafernanda.lima@gmail.combom"); a latência de 1,08 s no turno do e-mail é a mais
  alta. É comportamento real, não editado. No `segunda_via-latency` o e-mail saiu limpo.
