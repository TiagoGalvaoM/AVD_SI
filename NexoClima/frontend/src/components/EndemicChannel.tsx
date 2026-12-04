import { useCallback, useEffect, useState } from 'react';
import { AlertCircle, TrendingUp, Info } from 'lucide-react';
import {
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  Line,
  ComposedChart,
} from 'recharts';

type DiseaseType = 'dengue' | 'chikungunya' | 'zika';

interface EndemicBand {
  week: number;
  epiweek_label: string;
  p25: number;
  p50: number;
  p75: number;
  p90: number;
  min: number;
  max: number;
  mean: number;
  years_count: number;
  sufficient_data: boolean;
}

interface CurrentWeekData {
  week: number;
  epiweek: string;
  cases: number;
  classification?: string;
  alert_level?: string;
  p50?: number;
  p75?: number;
  p90?: number;
}

interface EndemicChannelData {
  disease: string;
  metric: string;
  historical_period: string;
  current_year: number;
  endemic_bands: EndemicBand[];
  current_year_data: CurrentWeekData[];
  total_weeks: number;
  years_available: number;
  min_years_required: number;
  sufficient_historical_data: boolean;
  generated_at: string;
}

export const EndemicChannel = () => {
  const [selectedDisease, setSelectedDisease] = useState<DiseaseType>('dengue');
  const [data, setData] = useState<EndemicChannelData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchEndemicChannel = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const response = await fetch(
        // InfoDengue (casos estimados): 7 anos completos anteriores como histórico, ano corrente para comparação
        `/api/v1/endemic-channel?disease=${selectedDisease}&metric=casos_est&start_year=${new Date().getFullYear() - 7}`
      );

      if (!response.ok) {
        throw new Error('Erro ao buscar canal endêmico');
      }

      const result = await response.json();
      setData(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro desconhecido');
    } finally {
      setLoading(false);
    }
  }, [selectedDisease]);

  useEffect(() => {
    fetchEndemicChannel();
  }, [fetchEndemicChannel]);


  const getChartData = () => {
    if (!data) return [];

    // Combinar bandas endêmicas com dados do ano atual
    return data.endemic_bands.map((band) => {
      const currentWeek = data.current_year_data.find((w) => w.week === band.week);

      return {
        week: band.epiweek_label,
        p25: band.p25,
        p50: band.p50,
        p75: band.p75,
        p90: band.p90,
        current: currentWeek?.cases || null,
        classification: currentWeek?.classification,
      };
    });
  };

  const getDiseaseColor = (disease: DiseaseType): string => {
    const colors = {
      dengue: '#ff6b6b',
      chikungunya: '#ffd93d',
      zika: '#6bcf7f',
    };
    return colors[disease];
  };

  const getAlertSummary = () => {
    if (!data || !data.current_year_data) return { epidemic: 0, warning: 0, normal: 0, success: 0, insufficient: 0 };

    return data.current_year_data.reduce(
      (acc, week) => {
        const level = week.alert_level || 'insufficient';
        acc[level] = (acc[level] || 0) + 1;
        return acc;
      },
      { epidemic: 0, warning: 0, normal: 0, success: 0, insufficient: 0 } as Record<string, number>
    );
  };

  const alertSummary = getAlertSummary();

  return (
    <div className="dashboard-grid">
      {/* Header */}
      <section className="card" style={{ gridColumn: '1 / -1' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
          <div>
            <h2 style={{ marginBottom: '8px', color: '#e0e0e0' }}>
              <TrendingUp size={20} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
              Canal Endêmico - Vigilância Epidemiológica
            </h2>
            <p style={{ fontSize: '0.85rem', color: '#b0b0b0', margin: 0 }}>
              Análise estatística baseada em percentis históricos (P25, P50, P75, P90) para identificação de surtos epidêmicos
            </p>
            {data && (
              <p style={{ fontSize: '0.8rem', color: '#999', marginTop: '4px' }}>
                📅 Período histórico: {data.historical_period} |
                Anos disponíveis: {data.years_available}/{data.min_years_required} (mínimo recomendado pela OMS)
              </p>
            )}
          </div>
          <div>
            <label htmlFor="disease-endemic" style={{ color: '#d0d0d0', marginRight: '8px' }}>
              Doença:
            </label>
            <select
              id="disease-endemic"
              value={selectedDisease}
              onChange={(e) => setSelectedDisease(e.target.value as DiseaseType)}
              style={{
                backgroundColor: '#2a2a2a',
                color: '#e0e0e0',
                border: '1px solid #444',
                padding: '6px 12px',
                borderRadius: '4px',
                fontSize: '0.9rem',
              }}
            >
              <option value="dengue">Dengue</option>
              <option value="chikungunya">Chikungunya</option>
              <option value="zika">Zika</option>
            </select>
          </div>
        </div>
      </section>

      {/* Aviso de dados insuficientes */}
      {data && !data.sufficient_historical_data && (
        <section
          className="card"
          style={{
            gridColumn: '1 / -1',
            backgroundColor: '#2a1f1a',
            borderLeft: '4px solid #ff9800',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
            <Info size={24} color="#ff9800" />
            <div>
              <h3 style={{ color: '#ff9800', fontSize: '1rem', margin: 0 }}>
                ⚠️ Dados Históricos Insuficientes
              </h3>
              <p style={{ fontSize: '0.85rem', color: '#d0d0d0', margin: '4px 0 0 0' }}>
                O Canal Endêmico requer no mínimo {data.min_years_required} anos de dados históricos para classificação estatística confiável.
                Atualmente temos apenas {data.years_available} ano(s). O gráfico abaixo mostra os dados disponíveis para referência,
                mas as classificações de alerta devem ser interpretadas com cautela.
              </p>
            </div>
          </div>
        </section>
      )}

      {loading ? (
        <div style={{ gridColumn: '1 / -1', textAlign: 'center', padding: '40px', color: '#b0b0b0' }}>
          Carregando canal endêmico...
        </div>
      ) : error ? (
        <div style={{ gridColumn: '1 / -1', textAlign: 'center', padding: '40px', color: '#ff6b6b' }}>
          <AlertCircle size={24} style={{ verticalAlign: 'middle' }} /> Erro: {error}
        </div>
      ) : data ? (
        <>
          {/* Gráfico do Canal Endêmico */}
          <section className="card" style={{ gridColumn: '1 / -1', minHeight: '500px' }}>
            <h3 style={{ color: '#e0e0e0', marginBottom: '16px' }}>
              📊 Canal Endêmico - {data.disease.charAt(0).toUpperCase() + data.disease.slice(1)} {data.current_year}
            </h3>

            <ResponsiveContainer width="100%" height={400}>
              <ComposedChart data={getChartData()} margin={{ top: 10, right: 30, left: 10, bottom: 10 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#333" />
                <XAxis
                  dataKey="week"
                  stroke="#b0b0b0"
                  style={{ fontSize: '0.75rem', fill: '#b0b0b0' }}
                  interval={3}
                />
                <YAxis
                  stroke="#b0b0b0"
                  label={{ value: 'Casos', angle: -90, position: 'insideLeft', fill: '#b0b0b0' }}
                  style={{ fontSize: '0.75rem', fill: '#b0b0b0' }}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#1a1a1a',
                    border: '1px solid #444',
                    borderRadius: '4px',
                    color: '#e0e0e0',
                  }}
                  labelStyle={{ color: '#e0e0e0' }}
                />
                <Legend
                  wrapperStyle={{ color: '#e0e0e0', fontSize: '0.85rem' }}
                  iconType="square"
                />

                {/* Área P0-P25 (Baixo) */}
                <Area
                  type="monotone"
                  dataKey="p25"
                  fill="#4caf50"
                  fillOpacity={0.3}
                  stroke="none"
                  name="P25 - Baixo"
                />

                {/* Área P25-P75 (Esperado) */}
                <Area
                  type="monotone"
                  dataKey="p75"
                  fill="#2196f3"
                  fillOpacity={0.3}
                  stroke="none"
                  name="P75 - Esperado"
                />

                {/* Área P75-P90 (Alerta) */}
                <Area
                  type="monotone"
                  dataKey="p90"
                  fill="#ff9800"
                  fillOpacity={0.3}
                  stroke="none"
                  name="P90 - Alerta"
                />

                {/* Linha P50 (Mediana) */}
                <Line
                  type="monotone"
                  dataKey="p50"
                  stroke="#2196f3"
                  strokeWidth={2}
                  dot={false}
                  name="P50 - Mediana"
                />

                {/* Linha do ano atual */}
                <Line
                  type="monotone"
                  dataKey="current"
                  stroke={getDiseaseColor(selectedDisease)}
                  strokeWidth={3}
                  dot={{ fill: getDiseaseColor(selectedDisease), r: 4 }}
                  name={`Casos ${data.current_year}`}
                  connectNulls={false}
                />
              </ComposedChart>
            </ResponsiveContainer>

            {/* Legenda explicativa */}
            <div style={{ marginTop: '16px', padding: '12px', backgroundColor: '#1a1a1a', borderRadius: '8px' }}>
              <p style={{ fontSize: '0.85rem', color: '#d0d0d0', marginBottom: '8px', fontWeight: 'bold' }}>
                📊 Interpretação das Faixas:
              </p>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '12px' }}>
                <span style={{ fontSize: '0.8rem', color: '#ccc' }}>
                  <span style={{
                    display: 'inline-block',
                    width: '12px',
                    height: '12px',
                    backgroundColor: '#4caf50',
                    marginRight: '6px',
                    verticalAlign: 'middle',
                  }}></span>
                  <strong>Baixo:</strong> Abaixo de P25
                </span>
                <span style={{ fontSize: '0.8rem', color: '#ccc' }}>
                  <span style={{
                    display: 'inline-block',
                    width: '12px',
                    height: '12px',
                    backgroundColor: '#2196f3',
                    marginRight: '6px',
                    verticalAlign: 'middle',
                  }}></span>
                  <strong>Esperado:</strong> Entre P25-P75
                </span>
                <span style={{ fontSize: '0.8rem', color: '#ccc' }}>
                  <span style={{
                    display: 'inline-block',
                    width: '12px',
                    height: '12px',
                    backgroundColor: '#ff9800',
                    marginRight: '6px',
                    verticalAlign: 'middle',
                  }}></span>
                  <strong>Alerta:</strong> Entre P75-P90
                </span>
                <span style={{ fontSize: '0.8rem', color: '#ccc' }}>
                  <span style={{
                    display: 'inline-block',
                    width: '12px',
                    height: '12px',
                    backgroundColor: '#d32f2f',
                    marginRight: '6px',
                    verticalAlign: 'middle',
                  }}></span>
                  <strong>Epidemia:</strong> Acima de P90
                </span>
              </div>
            </div>
          </section>

          {/* Resumo de Alertas */}
          <section className="card" style={{ gridColumn: '1 / 2' }}>
            <h3 style={{ color: '#e0e0e0', marginBottom: '16px' }}>📈 Resumo de Classificações</h3>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div style={{
                padding: '12px',
                backgroundColor: '#1a1a1a',
                borderRadius: '6px',
                borderLeft: '3px solid #d32f2f',
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ fontSize: '0.85rem', color: '#d0d0d0' }}>🔴 Epidemia (&gt; P90)</span>
                  <span style={{ fontSize: '1.5rem', fontWeight: 'bold', color: '#d32f2f' }}>
                    {alertSummary.epidemic || 0}
                  </span>
                </div>
              </div>

              <div style={{
                padding: '12px',
                backgroundColor: '#1a1a1a',
                borderRadius: '6px',
                borderLeft: '3px solid #ff9800',
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ fontSize: '0.85rem', color: '#d0d0d0' }}>🟠 Alerta (P75-P90)</span>
                  <span style={{ fontSize: '1.5rem', fontWeight: 'bold', color: '#ff9800' }}>
                    {alertSummary.warning || 0}
                  </span>
                </div>
              </div>

              <div style={{
                padding: '12px',
                backgroundColor: '#1a1a1a',
                borderRadius: '6px',
                borderLeft: '3px solid #2196f3',
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ fontSize: '0.85rem', color: '#d0d0d0' }}>🔵 Esperado (P25-P75)</span>
                  <span style={{ fontSize: '1.5rem', fontWeight: 'bold', color: '#2196f3' }}>
                    {alertSummary.normal || 0}
                  </span>
                </div>
              </div>

              <div style={{
                padding: '12px',
                backgroundColor: '#1a1a1a',
                borderRadius: '6px',
                borderLeft: '3px solid #4caf50',
              }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ fontSize: '0.85rem', color: '#d0d0d0' }}>🟢 Baixo (&lt; P25)</span>
                  <span style={{ fontSize: '1.5rem', fontWeight: 'bold', color: '#4caf50' }}>
                    {alertSummary.success || 0}
                  </span>
                </div>
              </div>

              {alertSummary.insufficient > 0 && (
                <div style={{
                  padding: '12px',
                  backgroundColor: '#1a1a1a',
                  borderRadius: '6px',
                  borderLeft: '3px solid #999',
                }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontSize: '0.85rem', color: '#d0d0d0' }}>⚪ Dados Insuficientes</span>
                    <span style={{ fontSize: '1.5rem', fontWeight: 'bold', color: '#999' }}>
                      {alertSummary.insufficient}
                    </span>
                  </div>
                </div>
              )}
            </div>
          </section>

          {/* Tabela de Semanas Recentes */}
          <section className="card" style={{ gridColumn: '2 / -1' }}>
            <h3 style={{ color: '#e0e0e0', marginBottom: '16px' }}>
              📅 Últimas Semanas Epidemiológicas
            </h3>
            <div style={{ maxHeight: '400px', overflowY: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                <thead style={{ position: 'sticky', top: 0, backgroundColor: '#2a2a2a', zIndex: 1 }}>
                  <tr>
                    <th style={{ padding: '10px', textAlign: 'left', color: '#e0e0e0', borderBottom: '1px solid #444' }}>
                      Semana
                    </th>
                    <th style={{ padding: '10px', textAlign: 'right', color: '#e0e0e0', borderBottom: '1px solid #444' }}>
                      Casos
                    </th>
                    <th style={{ padding: '10px', textAlign: 'center', color: '#e0e0e0', borderBottom: '1px solid #444' }}>
                      Classificação
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.current_year_data
                    .slice()
                    .reverse()
                    .slice(0, 15)
                    .map((week) => (
                      <tr key={week.epiweek} style={{ borderBottom: '1px solid #333' }}>
                        <td style={{ padding: '10px', color: '#d0d0d0' }}>{week.epiweek}</td>
                        <td style={{ padding: '10px', textAlign: 'right', color: '#ffa726', fontWeight: 'bold' }}>
                          {week.cases}
                        </td>
                        <td style={{ padding: '10px', textAlign: 'center' }}>
                          <span
                            style={{
                              display: 'inline-block',
                              padding: '4px 12px',
                              borderRadius: '12px',
                              fontSize: '0.75rem',
                              fontWeight: 'bold',
                              backgroundColor:
                                week.alert_level === 'epidemic'
                                  ? '#d32f2f'
                                  : week.alert_level === 'warning'
                                  ? '#ff9800'
                                  : week.alert_level === 'normal'
                                  ? '#2196f3'
                                  : week.alert_level === 'success'
                                  ? '#4caf50'
                                  : '#666',
                              color: '#fff',
                            }}
                          >
                            {week.classification || 'N/A'}
                          </span>
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : null}
    </div>
  );
};
