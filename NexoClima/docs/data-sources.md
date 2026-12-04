# Fontes de Dados - NexoClima

## Fonte 1: Open-Meteo (Meteorologia)

**Nome**: Open-Meteo Weather API
**Órgão responsável**: Open-Meteo (Serviço público)
**URL**: https://api.open-meteo.com/v1/forecast
**Tipo**: API REST pública

**Autenticação**: Não requerida (uso não-comercial)
**Frequência de atualização**: Horária
**Unidade territorial**: Coordenadas geográficas (lat/lon)
**Coordenadas Recife**: -8.05, -34.9

**Campos utilizados**:
- `temperature_2m`: Temperatura a 2m (°C)
- `precipitation`: Precipitação acumulada (mm)
- `rain`: Chuva (mm)
- `precipitation_probability`: Probabilidade de precipitação (%)
- `relative_humidity_2m`: Umidade relativa (%)
- `wind_speed_10m`: Velocidade do vento a 10m (km/h)
- `weather_code`: Código meteorológico WMO
- `time`: Timestamp das observações

**Exemplo de Request**:
```
GET https://api.open-meteo.com/v1/forecast?latitude=-8.05&longitude=-34.9&hourly=temperature_2m,precipitation,rain,precipitation_probability,relative_humidity_2m,wind_speed_10m,weather_code&timezone=America/Recife
```

**Limitações**:
- Limite de 10.000 requests/dia (não-comercial)
- Dados de forecast, não observações reais de estações
- Cobertura limitada a previsões meteorológicas

**Licença**: Attribution 4.0 International (CC BY 4.0)
**Status**: ✅ Validada (Fonte primária para POC)

**Documentação**: https://open-meteo.com/en/docs

---

## Fonte 2: Portal de Dados Abertos do Recife (Em análise)

**Nome**: Portal de Dados Abertos da Prefeitura do Recife
**Órgão responsável**: Prefeitura do Recife
**URL**: http://dados.recife.pe.gov.br/
**Tipo**: CKAN

**Autenticação**: A investigar
**Frequência de atualização**: Varia por dataset
**Unidade territorial**: Bairros/Regionais de Recife

**Datasets de interesse** (a investigar):
- Equipamentos de saúde
- Dados territoriais
- Indicadores socioeconômicos
- Dados ambientais

**Status**: 🔍 Em análise
**Próximos passos**:
- Explorar catálogo de datasets
- Identificar API CKAN
- Validar formato de acesso
- Documentar campos disponíveis

---

## Fonte 3: OpenDataSUS / DATASUS (Planejada)

**Nome**: Dados públicos de saúde
**Órgão responsável**: Ministério da Saúde
**URL**: https://opendatasus.saude.gov.br/
**Tipo**: A investigar (API, CSV, arquivos)

**Status**: 📋 Planejada para Fase 3
**Objetivo**: Integrar indicadores de saúde pública
**Limitações**: Pode exigir download de arquivos bulk, não API em tempo real

---

## Fonte 4: CEMADEN (Futuro - Opcional)

**Nome**: Centro Nacional de Monitoramento e Alertas de Desastres Naturais
**Órgão responsável**: MCTI
**URL**: http://www.cemaden.gov.br/
**Tipo**: A investigar

**Status**: 💡 Opcional
**Justificativa**: Dados reais de estações pluviométricas, caso Open-Meteo seja insuficiente

---

## Fonte 5: InfoDengue (Fiocruz / FGV) — Ativa
- **URL**: https://info.dengue.mat.br/api/alertcity (sem chave)
- **Dados**: casos notificados, `casos_est` (nowcasting) com intervalo, nível de alerta, Rt,
  incidência/100 mil — dengue, chikungunya e zika; Recife (IBGE 2611606), por SE.
- **Cobertura**: 2015 → SE corrente (zika até fev/2024).
- **Coleta**: diária (últimas 12 SEs, que são revisadas); carga histórica com
  `scripts/backfill_climate_health.py`.

## Fonte 6: Open-Meteo Historical Weather (ERA5) — Ativa
- **URL**: https://archive-api.open-meteo.com/v1/archive (sem chave)
- **Dados**: chuva, temperatura média/máxima e umidade média diárias para o ponto de Recife.
- **Cobertura**: 2015 → ~2 dias atrás. **Coleta**: diária (últimos 30 dias).
- **Observação**: a API devolve 500 intermitentes para janelas longas; o conector busca
  por ano e variável, com retentativas. A reanálise subestima o total absoluto de chuva.

## Fonte 7: SINAN / DATASUS — Leptospirose — Ativa (carga manual)
- **URL**: `ftp://ftp.datasus.gov.br/dissemin/publicos/SINAN/DADOS/{FINAIS,PRELIM}/LEPTBRaa.dbc`
  (arquivo nacional por ano; FINAIS quando consolidado, senão PRELIM).
- **Formato**: `.dbc` = cabeçalho DBF + corpo comprimido com PKWare DCL implode. Lido em
  Python puro (`app/ingestion/datasus_dbc.py`), sem dependência externa.
- **Filtro**: residentes de Recife (`ID_MN_RESI = 261160`), semana pela data de primeiros
  sintomas (`DT_SIN_PRI`).
- **Indicadores** (semanais): `lepto_notificados`, `lepto_confirmados` (`CLASSI_FIN = 1`),
  `lepto_enchente` (contato com água/lama de enchente, `ANT_CB_LAM = 1`), `lepto_obitos`
  (`EVOLUCAO = 2`).
- **Cobertura**: 2015 → ~2 meses atrás (o PRELIM é publicado com atraso e revisado).
- **Carga**: `poetry run python scripts/load_sinan_leptospirose.py [ano]` (cache em
  `backend/.cache/sinan`). Atualizar mensalmente.
- **Observação**: o CKAN do Recife não publica leptospirose; o FTP é a única fonte aberta.

## Fonte 8: Microdados de arboviroses por distrito (Dados Abertos Recife) — Ativa (carga manual)
- **URL**: https://dados.recife.pe.gov.br/dataset/casos-de-dengue-zika-e-chikungunya (CSV por doença e ano)
- **Dados**: notificações de dengue, chikungunya e zika de residentes, com distrito sanitário
  (`ID_DISTRIT` / `co_distrito_residencia`), data de início dos sintomas e classificação final.
- **Cobertura**: 2015 → último ano fechado (publicação anual).
- **Formato**: varia por ano (separador `,` ou `;`, dois dicionários de colunas, números como
  "117.0"); normalizado em `app/ingestion/recife_arbo_microdata.py`.
- **Cuidados**: classificação SINAN — dengue 10/11/12 confirmado, 5 descartado; chikungunya 13
  confirmado, 5 descartado; zika 1 confirmado, 2 descartado. O arquivo “Zika 2021” do portal
  contém os dados de chikungunya 2021 e é descartado pelo CID do agravo. 12–19% das notificações
  de dengue de 2015–2016 não têm distrito.
- **Carga**: `poetry run python scripts/load_recife_arbo_districts.py` (fonte `recife_arbo_ds`,
  um território `health_district` por DS). Rodar uma vez por ano, quando a prefeitura publicar
  o ano anterior.

Ver ADRs 006, 007 e 008 para como essas fontes alimentam as análises Clima × Doenças.

## Critérios de Seleção de Fontes

1. **Disponibilidade pública**: Dados acessíveis sem credenciais especiais
2. **Atualização regular**: Fonte mantida e atualizada
3. **Relevância**: Dados úteis para vigilância em saúde/desastres
4. **Formato acessível**: API REST, CKAN, ou CSV bem documentado
5. **Licença permissiva**: Uso permitido em projeto acadêmico

---

## Processo de Validação de Nova Fonte

Antes de implementar conector:

1. ✅ Verificar que a fonte existe e responde
2. ✅ Documentar estrutura de dados retornados
3. ✅ Confirmar campos úteis ao projeto
4. ✅ Testar manualmente pelo menos 3 requisições
5. ✅ Registrar limitações (rate limit, autenticação, etc)
6. ✅ Atualizar este documento
7. ✅ Criar ADR se decisão arquitetural envolvida

---

## Template para Nova Fonte

```markdown
## Fonte X: [Nome]

**Nome**:
**Órgão responsável**:
**URL**:
**Tipo**: API | CSV | Excel | CKAN | Outro

**Autenticação**:
**Frequência de atualização**:
**Campos utilizados**:
- campo1: descrição
- campo2: descrição

**Unidade territorial**:
**Limitações**:
**Licença**:
**Status**: validada | em análise | indisponível

**Exemplo de Request**:
```

---

## Histórico

- **2024-10-23**: Criação do documento, validação Open-Meteo como fonte primária
- **2026-12-03**: Fonte 7 (SINAN/DATASUS, leptospirose) e Fonte 8 (microdados por distrito)
