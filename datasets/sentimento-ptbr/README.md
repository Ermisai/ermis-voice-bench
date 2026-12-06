# sentimento-ptbr — customer sentiment per utterance (PT-BR)

415 Brazilian Portuguese customer utterances from service calls, each with the agent's previous utterance, one human
sentiment label and the label returned by the Ermis Voice sentiment feature. It accompanies the "Customer sentiment"
section of the Ermis Voice Technical Report.

[Português abaixo](#português)

## English

**All text is synthetic or hand-written. No real customer data.**

| `origem` | rows | what it is |
|---|---:|---|
| `bateria_simulada` | 290 | customer turns from the simulated-call battery (LLM-driven callers with personas such as irritated, sarcastic, elderly) |
| `roteiro_ligabr` | 65 | customer lines from synthetic call scripts written for the LigaBR corpus |
| `escrito_a_mao` | 60 | hard cases written by hand (irony, polite complaints, formal thanks) |

Columns (`sentimento-ptbr.csv`, UTF-8):

- `id`, `origem`
- `fala_anterior_agente`: the agent's previous utterance (context)
- `fala_cliente`: the customer utterance to label
- `rotulo_humano`: `negativo` / `neutro` / `positivo`, from one human annotator who saw the same two texts
- `rotulo_ermis`: label from the Ermis Voice sentiment feature (engine 0.5.4) with the default `sensitivity="balanced"`:
  a `negativo`/`positivo` label is returned only if its probability is at least 0.7, otherwise `neutro`
- `rotulo_ermis_sem_limiar`: the most probable class, without the threshold
- `prob_negativo`, `prob_neutro`, `prob_positivo`: the feature's class probabilities

Metrics (human = reference; `python3 metricas.py` recomputes them):

| Ermis setting | accuracy | macro-F1 | Cohen's kappa | NEG precision / recall | POS precision / recall |
|---|---:|---:|---:|---:|---:|
| `balanced` (default, p ≥ 0.7) | 0.87 | 0.82 | 0.73 | 0.75 / 0.94 | 0.85 / 0.63 |
| no threshold | 0.90 | 0.86 | 0.79 | 0.75 / 0.97 | 0.85 / 0.79 |

Confusion matrix, `balanced` (rows human, columns Ermis; NEG/NEU/POS): `[[58, 4, 0], [19, 264, 7], [0, 23, 40]]`.

Label distribution (human): 62 negative, 290 neutral, 63 positive.

Limitations: a single annotator; the text is synthetic, so real calls (ASR errors, longer turns) may differ.

License: CC BY 4.0, like the rest of the benchmark data (see `../../DATASET_LICENSE`).

## Português

415 falas de cliente em português do Brasil, cada uma com a fala anterior do agente, um rótulo humano de sentimento e
o rótulo devolvido pelo recurso de sentimento do Ermis Voice. Acompanha a seção "Customer sentiment" do relatório
técnico do Ermis Voice.

**Todo o texto é sintético ou escrito à mão. Não há dados de clientes reais.** Origens: 290 da bateria de ligações
simuladas (`bateria_simulada`), 65 de roteiros sintéticos do corpus LigaBR (`roteiro_ligabr`) e 60 casos difíceis
escritos à mão (`escrito_a_mao`).

Colunas: `id`, `origem`, `fala_anterior_agente`, `fala_cliente`, `rotulo_humano` (uma pessoa anotadora, vendo os mesmos
dois textos), `rotulo_ermis` (recurso de sentimento do Ermis Voice, engine 0.5.4, `sensitivity="balanced"`, o padrão:
`negativo`/`positivo` só com probabilidade ≥ 0,7, senão `neutro`), `rotulo_ermis_sem_limiar` (classe mais provável) e as
probabilidades `prob_negativo`, `prob_neutro`, `prob_positivo`.

Métricas (humano = referência; `python3 metricas.py` recalcula): `balanced` acurácia 0,87, macro-F1 0,82, kappa 0,73;
sem limiar acurácia 0,90, macro-F1 0,86, kappa 0,79. Tabela completa e matriz de confusão na seção em inglês.

Limitações: uma única pessoa anotadora; texto sintético, ligações reais (erros de transcrição, falas longas) podem
diferir. Licença: CC BY 4.0, como os demais dados do benchmark (`../../DATASET_LICENSE`).
