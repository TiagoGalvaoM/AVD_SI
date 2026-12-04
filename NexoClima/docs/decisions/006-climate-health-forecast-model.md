# ADR 006: Análise Chuva × Arboviroses com modelo validado e uso condicional da chuva

## Status
Aceito (dezembro/2026)

## Contexto
O diferencial do NexoClima é relacionar chuva e arboviroses para antecipar risco em
Recife. Até novembro/2026 o sistema não tinha séries sobrepostas para isso: casos só de
2024 (Dados Abertos, SINAN) e 13 semanas de 2025 (InfoDengue, com data fixa no conector),
e chuva observada (APAC) apenas em tempo quase real.

## Decisão
1. **Dados**
   - Casos: InfoDengue `casos_est` (nowcasting) de 2015 até a SE corrente, para
     dengue, chikungunya e zika (zika publicada só até fev/2024). Coleta diária das
     últimas 12 SEs, que são revisadas.
   - Chuva/temperatura/umidade: Open-Meteo Historical (reanálise ERA5) diária desde
     2015 para o ponto de Recife, coleta diária dos últimos 30 dias.
   - Chuva futura: previsão Open-Meteo (16 dias) + climatologia para o restante.
2. **Análise** (`app/analytics/climate_health.py`, `GET /api/v1/climate-health/{doença}`)
   - Perfil de defasagem: Spearman entre chuva acumulada em 4 semanas e casos 0–16
     semanas depois, bruto e dessazonalizado.
   - Dois modelos ridge em log(casos+1), um por horizonte (1–8 semanas):
     base (casos recentes + harmônicos sazonais) e base + anomalia de chuva
     (10 semanas anteriores e h seguintes), ativa só em fev–jun.
   - Validação temporal rolling-origin desde 2022. **A chuva só entra na projeção
     se reduzir o MAE médio (h = 2, 4, 8) em mais de 1%.**
   - Risco: projeção comparada ao canal endêmico (quartis dos 7 anos anteriores).

## Resultados na implantação (dados até SE 47/2026)
| doença | pico de defasagem | ρ bruto | ρ dessazonalizado | ganho do modelo com chuva |
|---|---|---|---|---|
| dengue | 2 semanas | 0,18 | −0,19 | −2,7% de erro → usa chuva |
| chikungunya | 6 semanas | 0,27 | 0,01 | +4,5% de erro → não usa |
| zika | 0 semanas | 0,29 | 0,08 | série encerrada (sem projeção) |

Leitura: a chuva marca **quando** a temporada começa, mas anos mais chuvosos não tiveram,
por si só, mais casos. O efeito útil para previsão é pequeno e concentrado na fase de
crescimento (fev–jun) da dengue.

## Alternativas consideradas
- **Correlação simples como "risco"**: rejeitada — confunde sazonalidade com efeito da
  chuva e não diz nada sobre erro de previsão.
- **Chuva sempre no modelo**: rejeitada — piorou a previsão da chikungunya.
- **Efeito da chuva variando suavemente no ano (interação com harmônicos)**: testado,
  sem ganho sobre o indicador fev–jun, que também é mais interpretável.
- **Modelos mais complexos (GAM/DLNM, ML)**: possível evolução; exigem mais
  dependências e o ganho precisa ser demonstrado na mesma validação temporal.

## Limitações
- ERA5 subestima o total de chuva de Recife (~1.400 vs ~2.200 mm/ano); serve para
  variação semanal, não para volumes absolutos.
- Dados municipais; o efeito pode ser diferente por distrito/bairro.
- Associação estatística, não causalidade.
