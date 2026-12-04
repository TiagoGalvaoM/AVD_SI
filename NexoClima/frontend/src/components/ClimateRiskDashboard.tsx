import { useState, useEffect } from 'react';
import { CloudRain, AlertTriangle, Shield, MapPin, BarChart3 } from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts';

interface RiskAreaData {
  indicator: string;
  name: string;
  total_ocorrencias: number;
  days_with_data: number;
  avg_per_day: number;
  period: string;
}

interface NeighborhoodRiskData {
  neighborhood: string;
  total_atendimentos: number;
  risk_level: string[];
  avg_per_month: number;
  period: string;
}

interface RainfallData {
  reference_time: string;
  value: number;
  unit: string;
}

export const ClimateRiskDashboard = () => {
  const [riskAreasData, setRiskAreasData] = useState<RiskAreaData[]>([]);
  const [neighborhoodsData, setNeighborhoodsData] = useState<NeighborhoodRiskData[]>([]);
  const [rainfallData, setRainfallData] = useState<RainfallData[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchAllData();
  }, []);

  const fetchAllData = async () => {
    setLoading(true);
    setError(null);

    try {
      // Buscar dados SEDEC - áreas de risco
      const riskResponse = await fetch('/api/v1/geography/sedec/risk-areas');
      const riskData = await riskResponse.json();
      setRiskAreasData(riskData.risk_areas || []);

      // Buscar top bairros SEDEC
      const neighResponse = await fetch('/api/v1/geography/sedec/neighborhoods?top_n=15');
      const neighData = await neighResponse.json();
      setNeighborhoodsData(neighData.neighborhoods || []);

      // Chuva diária observada (reanálise ERA5) dos últimos 30 dias
      const rainfallResponse = await fetch('/api/v1/measurements?indicator=rain_daily&limit=30');
      const rainfallDataRaw = await rainfallResponse.json();
      setRainfallData(rainfallDataRaw || []);

    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao carregar dados');
    } finally {
      setLoading(false);
    }
  };

  const getRiskColor = (riskLevel: string): string => {
    if (riskLevel.includes('R4')) return '#dc2626';
    if (riskLevel.includes('R3')) return '#f59e0b';
    if (riskLevel.includes('R2')) return '#eab308';
    return '#6b7280';
  };

  const getRiskLevelName = (indicator: string): string => {
    if (indicator.includes('r4')) return 'Alto (R4)';
    if (indicator.includes('r3')) return 'Médio (R3)';
    if (indicator.includes('r2')) return 'Baixo (R2)';
    return 'Desconhecido';
  };

  // Preparar dados para gráfico de barras de áreas de risco
  const riskBarData = riskAreasData.map(area => ({
    name: getRiskLevelName(area.indicator),
    total: area.total_ocorrencias,
    media_dia: area.avg_per_day,
    color: getRiskColor(area.indicator)
  }));

  // Preparar dados de chuva para correlação
  const rainfallChartData = [...rainfallData].reverse().map(r => ({
    date: new Date(r.reference_time).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', timeZone: 'UTC' }),
    chuva: r.value,
  }));

  return (
    <div className="dashboard-grid">
      {/* Header */}
      <section className="card" style={{ gridColumn: '1 / -1' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <h2 style={{ marginBottom: '8px', color: '#e0e0e0' }}>
              <CloudRain size={20} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
              Risco Climático - Vulnerabilidade a Eventos Extremos
            </h2>
            <p style={{ fontSize: '0.85rem', color: '#b0b0b0', margin: 0 }}>
              📊 Integração: <strong style={{ color: '#d0d0d0' }}>Dados de Chuva (APAC/Open-Meteo)</strong> +{' '}
              <strong style={{ color: '#d0d0d0' }}>Atendimentos Defesa Civil (SEDEC)</strong> |
              🎯 Objetivo: <strong style={{ color: '#d0d0d0' }}>Identificar áreas vulneráveis a alagamentos e deslizamentos</strong>
            </p>
          </div>
        </div>
      </section>

      {loading ? (
        <section className="card" style={{ gridColumn: '1 / -1', textAlign: 'center', padding: '40px' }}>
          <p style={{ color: '#b0b0b0' }}>Carregando dados de risco climático...</p>
        </section>
      ) : error ? (
        <section className="card" style={{ gridColumn: '1 / -1', textAlign: 'center', padding: '40px' }}>
          <p style={{ color: '#ff6b6b' }}>Erro: {error}</p>
        </section>
      ) : (
        <>
          {/* Cards de KPI - Áreas de Risco */}
          <section className="card">
            <h3 style={{ color: '#e0e0e0', marginBottom: '12px' }}>
              <Shield size={18} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
              Áreas de Risco Alto (R4)
            </h3>
            {riskAreasData.find(a => a.indicator.includes('r4')) ? (
              <div>
                <p style={{ fontSize: '2rem', fontWeight: 'bold', color: '#dc2626', margin: '8px 0' }}>
                  {riskAreasData.find(a => a.indicator.includes('r4'))?.total_ocorrencias.toLocaleString('pt-BR')}
                </p>
                <p style={{ fontSize: '0.85rem', color: '#d0d0d0' }}>Atendimentos em 2024</p>
                <p style={{ fontSize: '0.8rem', color: '#b0b0b0', marginTop: '8px' }}>
                  Média: {riskAreasData.find(a => a.indicator.includes('r4'))?.avg_per_day.toFixed(1)} atendimentos/dia
                </p>
              </div>
            ) : (
              <p className="no-data">Sem dados</p>
            )}
          </section>

          <section className="card">
            <h3 style={{ color: '#e0e0e0', marginBottom: '12px' }}>
              <Shield size={18} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
              Áreas de Risco Médio (R3)
            </h3>
            {riskAreasData.find(a => a.indicator.includes('r3')) ? (
              <div>
                <p style={{ fontSize: '2rem', fontWeight: 'bold', color: '#f59e0b', margin: '8px 0' }}>
                  {riskAreasData.find(a => a.indicator.includes('r3'))?.total_ocorrencias.toLocaleString('pt-BR')}
                </p>
                <p style={{ fontSize: '0.85rem', color: '#d0d0d0' }}>Atendimentos em 2024</p>
                <p style={{ fontSize: '0.8rem', color: '#b0b0b0', marginTop: '8px' }}>
                  Média: {riskAreasData.find(a => a.indicator.includes('r3'))?.avg_per_day.toFixed(1)} atendimentos/dia
                </p>
              </div>
            ) : (
              <p className="no-data">Sem dados</p>
            )}
          </section>

          <section className="card">
            <h3 style={{ color: '#e0e0e0', marginBottom: '12px' }}>
              <Shield size={18} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
              Áreas de Risco Baixo (R2)
            </h3>
            {riskAreasData.find(a => a.indicator.includes('r2')) ? (
              <div>
                <p style={{ fontSize: '2rem', fontWeight: 'bold', color: '#eab308', margin: '8px 0' }}>
                  {riskAreasData.find(a => a.indicator.includes('r2'))?.total_ocorrencias.toLocaleString('pt-BR')}
                </p>
                <p style={{ fontSize: '0.85rem', color: '#d0d0d0' }}>Atendimentos em 2024</p>
                <p style={{ fontSize: '0.8rem', color: '#b0b0b0', marginTop: '8px' }}>
                  Média: {riskAreasData.find(a => a.indicator.includes('r2'))?.avg_per_day.toFixed(1)} atendimentos/dia
                </p>
              </div>
            ) : (
              <p className="no-data">Sem dados</p>
            )}
          </section>

          {/* Gráfico de Barras - Distribuição por Nível de Risco */}
          <section className="card chart-card" style={{ gridColumn: '1 / -1' }}>
            <h3 style={{ color: '#e0e0e0', marginBottom: '16px' }}>
              <BarChart3 size={20} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
              Distribuição de Atendimentos por Nível de Risco
            </h3>
            {riskBarData.length > 0 ? (
              <ResponsiveContainer width="100%" height={300}>
                <BarChart data={riskBarData} margin={{ top: 5, right: 30, left: 20, bottom: 5 }}>
                  <CartesianGrid stroke="#2c3a4f" vertical={false} />
                  <XAxis dataKey="name" stroke="#b0b0b0" style={{ fontSize: '0.85rem' }} />
                  <YAxis stroke="#b0b0b0" style={{ fontSize: '0.85rem' }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#1a1a1a',
                      border: '1px solid #444',
                      borderRadius: '8px',
                    }}
                    labelStyle={{ color: '#e0e0e0' }}
                  />
                  <Legend wrapperStyle={{ color: '#d0d0d0' }} />
                  <Bar dataKey="total" fill="#338ced" maxBarSize={48} radius={[4, 4, 0, 0]} name="Total de Atendimentos" isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <p className="no-data">Sem dados disponíveis</p>
            )}
          </section>

          {/* Gráfico de Linha - Precipitação Recente */}
          <section className="card chart-card" style={{ gridColumn: '1 / -1' }}>
            <h3 style={{ color: '#e0e0e0', marginBottom: '16px' }}>
              <CloudRain size={20} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
              Chuva diária em Recife · últimos 30 dias (ERA5)
            </h3>
            {rainfallChartData.length > 0 ? (
              <ResponsiveContainer width="100%" height={300}>
                <BarChart data={rainfallChartData} margin={{ top: 5, right: 30, left: 20, bottom: 5 }}>
                  <CartesianGrid stroke="#2c3a4f" vertical={false} />
                  <XAxis dataKey="date" stroke="#b0b0b0" style={{ fontSize: '0.75rem' }} />
                  <YAxis stroke="#b0b0b0" style={{ fontSize: '0.85rem' }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#1a1a1a',
                      border: '1px solid #444',
                      borderRadius: '8px',
                    }}
                    labelStyle={{ color: '#e0e0e0' }}
                  />
                  <Legend wrapperStyle={{ color: '#d0d0d0' }} />
                  <Bar dataKey="chuva" fill="#338ced" maxBarSize={18} radius={[3, 3, 0, 0]} name="Chuva (mm/dia)" isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <p className="no-data">Sem dados de precipitação disponíveis</p>
            )}
            <p style={{ fontSize: '0.75rem', color: '#888', marginTop: '12px', textAlign: 'center' }}>
              <AlertTriangle size={14} style={{ verticalAlign: 'middle' }} />
              {' '}Correlacionar picos de chuva com aumento de atendimentos da Defesa Civil
            </p>
          </section>

          {/* Tabela - Bairros Prioritários para Monitoramento */}
          <section className="card" style={{ gridColumn: '1 / -1' }}>
            <h3 style={{ color: '#e0e0e0', marginBottom: '16px' }}>
              <MapPin size={20} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
              Bairros Prioritários para Monitoramento de Risco Climático
            </h3>
            <p style={{ fontSize: '0.85rem', color: '#b0b0b0', marginBottom: '16px' }}>
              Bairros com maior número de atendimentos da SEDEC, indicando vulnerabilidade a eventos extremos
            </p>

            {neighborhoodsData.length > 0 ? (
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.9rem' }}>
                  <thead>
                    <tr style={{ borderBottom: '2px solid #444' }}>
                      <th style={{ padding: '12px', textAlign: 'left', color: '#d0d0d0' }}>Prioridade</th>
                      <th style={{ padding: '12px', textAlign: 'left', color: '#d0d0d0' }}>Bairro</th>
                      <th style={{ padding: '12px', textAlign: 'center', color: '#d0d0d0' }}>Total Atendimentos</th>
                      <th style={{ padding: '12px', textAlign: 'center', color: '#d0d0d0' }}>Média/Mês</th>
                      <th style={{ padding: '12px', textAlign: 'center', color: '#d0d0d0' }}>Risco Máximo</th>
                      <th style={{ padding: '12px', textAlign: 'left', color: '#d0d0d0' }}>Recomendação</th>
                    </tr>
                  </thead>
                  <tbody>
                    {neighborhoodsData.slice(0, 10).map((n, idx) => {
                      const hasR4 = n.risk_level.includes('R4');
                      const hasR3 = n.risk_level.includes('R3') || n.risk_level.includes('r3');
                      const riskLevel = hasR4 ? 'R4' : hasR3 ? 'R3' : 'R2';
                      const priorityLevel = idx < 3 ? 'CRÍTICA' : idx < 7 ? 'ALTA' : 'MÉDIA';
                      const priorityColor = idx < 3 ? '#dc2626' : idx < 7 ? '#f59e0b' : '#eab308';

                      return (
                        <tr key={idx} style={{ borderBottom: '1px solid #333' }}>
                          <td style={{ padding: '12px' }}>
                            <span style={{
                              padding: '4px 8px',
                              borderRadius: '4px',
                              backgroundColor: priorityColor,
                              color: '#fff',
                              fontSize: '0.75rem',
                              fontWeight: 'bold'
                            }}>
                              {priorityLevel}
                            </span>
                          </td>
                          <td style={{ padding: '12px', color: '#e0e0e0', fontWeight: 'bold' }}>{n.neighborhood}</td>
                          <td style={{ padding: '12px', textAlign: 'center', color: '#4fc3f7', fontWeight: 'bold' }}>
                            {n.total_atendimentos}
                          </td>
                          <td style={{ padding: '12px', textAlign: 'center', color: '#d0d0d0' }}>
                            {n.avg_per_month.toFixed(1)}
                          </td>
                          <td style={{ padding: '12px', textAlign: 'center' }}>
                            <span style={{
                              padding: '4px 8px',
                              borderRadius: '4px',
                              backgroundColor: getRiskColor(riskLevel),
                              color: '#fff',
                              fontSize: '0.8rem',
                              fontWeight: 'bold'
                            }}>
                              {riskLevel}
                            </span>
                          </td>
                          <td style={{ padding: '12px', color: '#b0b0b0', fontSize: '0.85rem' }}>
                            {hasR4 ? '🚨 Monitoramento contínuo durante chuvas' :
                             hasR3 ? '⚠️ Alerta preventivo em períodos chuvosos' :
                             '📊 Acompanhamento regular'}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="no-data">Sem dados de bairros disponíveis</p>
            )}
          </section>

          {/* Alerta de Recomendações */}
          <section className="card" style={{ gridColumn: '1 / -1', backgroundColor: '#1a2a3a', border: '2px solid #4fc3f7' }}>
            <h3 style={{ color: '#4fc3f7', marginBottom: '12px' }}>
              <AlertTriangle size={20} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
              Recomendações para Gestão de Risco
            </h3>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '16px' }}>
              <div>
                <h4 style={{ color: '#d0d0d0', fontSize: '0.9rem', marginBottom: '8px' }}>
                  🌧️ Monitoramento Meteorológico
                </h4>
                <ul style={{ color: '#b0b0b0', fontSize: '0.85rem', margin: 0, paddingLeft: '20px' }}>
                  <li>Acompanhar previsões de chuva intensa (&gt;30mm/dia)</li>
                  <li>Correlacionar precipitação com atendimentos históricos</li>
                  <li>Emitir alertas preventivos 24-48h antes</li>
                </ul>
              </div>
              <div>
                <h4 style={{ color: '#d0d0d0', fontSize: '0.9rem', marginBottom: '8px' }}>
                  🏘️ Ações em Bairros Prioritários
                </h4>
                <ul style={{ color: '#b0b0b0', fontSize: '0.85rem', margin: 0, paddingLeft: '20px' }}>
                  <li>Reforçar equipes SEDEC em áreas R4 durante chuvas</li>
                  <li>Realizar vistorias preventivas em períodos críticos</li>
                  <li>Preparar rotas de evacuação e abrigos temporários</li>
                </ul>
              </div>
              <div>
                <h4 style={{ color: '#d0d0d0', fontSize: '0.9rem', marginBottom: '8px' }}>
                  📊 Integração de Dados
                </h4>
                <ul style={{ color: '#b0b0b0', fontSize: '0.85rem', margin: 0, paddingLeft: '20px' }}>
                  <li>Cruzar dados de chuva (APAC) + SEDEC + Saúde</li>
                  <li>Identificar padrões de vulnerabilidade</li>
                  <li>Atualizar mapas de risco trimestralmente</li>
                </ul>
              </div>
            </div>
          </section>
        </>
      )}
    </div>
  );
};
