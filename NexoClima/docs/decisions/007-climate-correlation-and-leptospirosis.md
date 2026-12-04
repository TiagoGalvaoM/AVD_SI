# ADR 007: Correlação clima × doenças, temperatura no modelo e leptospirose

## Status
Aceito (dezembro/2026)

## Contexto
O retorno da orientação pediu foco na **correlação entre chuva e temperatura e as
doenças**. A ADR 006 tratava só de chuva × arboviroses e usava a correlação apenas como
perfil de defasagem. Faltavam: (a) temperatura como variável, (b) uma doença em que a
chuva tenha papel causal direto (leptospirose, por enchentes) e (c) um teste estatístico
que não superestime a significância em séries semanais autocorrelacionadas.

## Decisão
1. **Correlação** (`app/analytics/climate_correlation.py`,
   `GET /api/v1/climate-correlations[/{doença}]`)
   - Variáveis semanais: chuva da semana, chuva acumulada em 4 semanas, dias com chuva
     ≥ 20 mm, temperatura média, temperatura máxima e umidade relativa.
   - Spearman entre clima na semana t−k e casos na semana t, k = 0–12, em duas versões:
     bruta e **sem sazonalidade** (anomalia em relação à mediana da mesma semana do ano,
     casos em log). A versão sem sazonalidade é a principal: na bruta, qualquer coisa que
     varie com a estação “correlaciona”.
   - p-valor com **N efetivo** (Pyper & Peterman, 1998) para descontar a autocorrelação;
     **q-valor de Benjamini–Hochberg** sobre a grade de 6 × 13 testes.
   - Três níveis: *significativa* (q < 0,05), *indício* (p < 0,05 que não resiste à
     correção), *não significativa*.
   - Escala anual: Spearman entre totais anuais de casos e chuva / dias fortes /
     temperatura média, mais a correlação chuva × temperatura entre os anos
     (colinearidade).
2. **Temperatura no modelo de projeção**: cada doença testa quatro variantes
   (base, +chuva, +temperatura, +ambas) na mesma validação temporal; usa-se a de menor
   MAE entre as que melhoram mais de 1% sobre a base.
3. **Leptospirose** (Fonte 7, SINAN): notificações semanais de residentes. Como o SINAN
   publica com ~2 meses de atraso e as contagens são baixas, o modelo é **dirigido pelo
   clima** (sazonalidade + chuva em t, t−1, t−2 + temperatura, sem casos recentes),
   descartando as 4 semanas mais recentes por subnotificação. O risco é avaliado pela
   soma de 4 semanas contra o canal endêmico da mesma janela.
4. **Boletim**: página A4 em `#/boletim`, gerada pelo navegador (“Salvar como PDF”),
   sem biblioteca de PDF no backend.

## Resultados (dados até SE 47/2026)
| Doença | Associação semanal sem sazonalidade | Escala anual | Modelo escolhido |
|---|---|---|---|
| Leptospirose | chuva 4 sem. ρ = 0,28 (q = 0,02); dias fortes ρ = 0,20 (1 sem.) | chuva ρ = +0,82 (p = 0,002) | +chuva (−4% MAE) |
| Dengue | nenhuma significativa; temp. máxima ρ = 0,35 = *indício* (p = 0,008, q = 0,23) | chuva ρ = −0,80; temperatura ρ = +0,83 | +chuva (−2,7%) |
| Chikungunya | nenhuma | — | base |
| Zika | nenhuma (série até 2024) | — | base |

- Temperatura não reduziu o erro de projeção de nenhuma doença.
- Na escala anual, chuva e temperatura andam juntas (ρ = −0,68 entre os 11 anos: anos
  secos foram quentes, como em El Niño). Com 11 pontos não dá para separar o efeito do
  calor do da seca na dengue; o resultado é apresentado assim, sem atribuição causal.
- 49% das notificações de leptospirose relatam contato com água de enchente; o pico de
  2022 (557 notificações) coincide com as enchentes de maio/2022.

### Correlação parcial (efeito próprio)
Spearman parcial (resíduos dos postos após regressão na variável de controle; p com N
efetivo − nº de controles; BH entre as 6 variáveis). Chuva controlada pela temperatura
média; temperatura pela chuva de 4 semanas; umidade pelas duas.

| Doença | Semanal (ρ simples → parcial) | Anual, 11 anos (ρ simples → parcial) |
|---|---|---|
| Leptospirose | chuva 4 sem. +0,28 → +0,25; dias fortes +0,20 → +0,20 (ambas significativas); temperatura −0,14 → −0,04 | chuva +0,82 → +0,78 (p = 0,009); temperatura −0,46 → +0,22 |
| Dengue | chuva 4 sem. −0,20 → −0,11 (n.s.); temp. máx. +0,35 → +0,29 (indício) | chuva −0,80 → −0,57 (p = 0,08); temperatura +0,83 → +0,64 (p = 0,045) |

- Leptospirose: o efeito da chuva é próprio, não vem da temperatura.
- Dengue: a associação negativa com a chuva vinha em grande parte da temperatura (semanas e
  anos chuvosos são mais frescos); o calor mantém a maior parte da associação. Com 11 anos,
  o resultado anual é frágil.

## Consequências
- A tela **Correlações** mostra mapa de calor variável × defasagem, dispersão com
  medianas por faixa, perfil de defasagem e pequenos múltiplos anuais.
- O SINAN exige carga manual mensal (`scripts/load_sinan_leptospirose.py`).
- Correlação não implica causalidade; as telas e o boletim dizem isso explicitamente.

## Próximos passos (fora do escopo atual)
Registro das previsões para avaliar acerto ao longo do tempo; análise por distrito
sanitário; modelos com defasagem distribuída (DLNM) se houver mais anos de dados.
