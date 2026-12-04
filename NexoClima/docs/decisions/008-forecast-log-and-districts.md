# ADR 008: Registro de previsões e análise por distrito sanitário

## Status
Aceito (dezembro/2026)

## Contexto
1. O erro das projeções só era estimado por validação temporal (backtest), que refaz o passado
   com os dados de hoje. Não havia como saber o acerto do que o sistema de fato publicou, que
   inclui erros da previsão de chuva, revisões do nowcasting do InfoDengue e atraso do SINAN.
2. A análise clima × doenças era só para a cidade inteira. Os microdados públicos trazem o
   distrito sanitário de residência desde 2015, mas o sistema só carregava 2024–2025, com a
   classificação final interpretada errado (código 5 = descartado contado como confirmado).

## Decisão
### Registro de previsões (`app/analytics/forecast_log.py`, tabela `forecast_log`)
- Todo dia às 07h (e ao iniciar o servidor) grava a projeção do cenário de chuva normal de
  dengue, chikungunya e leptospirose. Chave (doença, semana de origem, semana-alvo); a primeira
  emissão de cada semana de origem é mantida (`ON CONFLICT DO NOTHING`).
- Avaliação (`GET /api/v1/forecast-log/{doença}`): uma previsão é avaliada quando a semana-alvo
  tem dado e saiu da janela de revisão (3 semanas para o InfoDengue; a leptospirose já descarta
  as semanas incompletas). Métricas por horizonte: erro médio absoluto real × esperado pelo
  backtest, viés, cobertura da faixa de 80%, acerto do nível de risco e alertas antecipados.
- Não há registro retroativo: reconstruir previsões passadas com dados revisados seria outro
  backtest. As primeiras avaliações saem no fim de dezembro de 2026.

### Análise por distrito (`app/analytics/district_analysis.py`)
- Dados: Fonte 8 (microdados 2015–2025, 8 distritos), carregada em `recife_arbo_ds`.
- O clima histórico é o mesmo para todos os distritos (ERA5 no ponto de Recife); a pergunta é
  se o mesmo clima se associa de forma diferente aos casos em cada distrito. Método idêntico ao
  da ADR 007 (Spearman sem sazonalidade, N efetivo, BH, parcial), aplicado por distrito.
- Pico típico: média das curvas anuais normalizadas (cada ano pesa igual).
- Chuva atual por distrito: estações APAC/CEMADEN dentro de cada polígono (ponto em polígono
  com o GeoJSON oficial), só para acompanhamento.
- Leptospirose fica de fora: o arquivo nacional do SINAN não traz distrito nem bairro.

## Resultados (dados até 2025)
- Dengue: nenhum distrito tem associação semanal significativa com chuva ou temperatura; a
  variação entre distritos (ρ de −0,28 a +0,12 com a chuva de 4 semanas) não é distinguível do
  acaso. Na escala anual, anos chuvosos tiveram menos notificações em 6 de 8 distritos.
- DS VII (morros do noroeste) e DS VIII (Ibura/Jordão) têm a associação mais fraca com o clima
  (inclusive na escala anual, onde não são significativos); o DS VII tem a menor proporção de
  notificações de dengue confirmadas (43%, contra 54–67% nos demais).
- DS IV e DS II concentram 32% das notificações de dengue; DS II e DS VII, 38% das de
  chikungunya.

## Consequências
- Os microdados precisam de carga anual (`scripts/load_recife_arbo_districts.py`).
- Sem população por distrito no sistema, não se calcula incidência; as comparações usam
  participação no total e associação com o clima.
