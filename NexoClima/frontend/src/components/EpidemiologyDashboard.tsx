import { useState } from 'react';
import { Bug, BarChart3, TrendingUp, AlertCircle, Calendar, Activity } from 'lucide-react';
import { useMeasurements } from '../hooks/useMeasurements';
import { EndemicChannel } from './EndemicChannel';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts';

type DiseaseType = 'dengue' | 'chikungunya' | 'zika';
type MetricType = 'casos_notificados' | 'casos_confirmados' | 'casos_descartados';

const DISEASES = {
  dengue: { name: 'Dengue', color: '#ff6b6b', prefix: 'dengue' },
  chikungunya: { name: 'Chikungunya', color: '#ffd93d', prefix: 'chik' },
  zika: { name: 'Zika', color: '#6bcf7f', prefix: 'zika' },
};

const METRICS = {
  casos_notificados: { name: 'Casos Notificados', unit: 'casos', color: '#3b82f6' },
  casos_confirmados: { name: 'Casos Confirmados', unit: 'casos', color: '#ef4444' },
  casos_descartados: { name: 'Casos Descartados', unit: 'casos', color: '#22c55e' },
};

export const EpidemiologyDashboard = () => {
  const [selectedDisease, setSelectedDisease] = useState<DiseaseType>('dengue');
  const [viewMode, setViewMode] = useState<'oficial' | 'historico' | 'endemico'>('oficial');

  // ========== DADOS OFICIAIS DO PORTAL RECIFE (2024-2025) ==========
  const getOfficialIndicator = (disease: DiseaseType, metric: MetricType) => {
    const prefix = DISEASES[disease].prefix;
    return `${prefix}_${metric}`;
  };

  // Buscar dados de cada métrica para a doença selecionada
  const notificadosData = useMeasurements({
    indicator: getOfficialIndicator(selectedDisease, 'casos_notificados'),
    limit: 110
  });
  const confirmadosData = useMeasurements({
    indicator: getOfficialIndicator(selectedDisease, 'casos_confirmados'),
    limit: 110
  });
  const descartadosData = useMeasurements({
    indicator: getOfficialIndicator(selectedDisease, 'casos_descartados'),
    limit: 110
  });

  // Última semana epidemiológica de cada doença
  const dengueNotif = useMeasurements({ indicator: 'dengue_casos_notificados', limit: 1 });
  const chikNotif = useMeasurements({ indicator: 'chik_casos_notificados', limit: 1 });
  const zikaNotif = useMeasurements({ indicator: 'zika_casos_notificados', limit: 1 });

  const dengueConf = useMeasurements({ indicator: 'dengue_casos_confirmados', limit: 1 });
  const chikConf = useMeasurements({ indicator: 'chik_casos_confirmados', limit: 1 });
  const zikaConf = useMeasurements({ indicator: 'zika_casos_confirmados', limit: 1 });

  // Converter semana epidemiológica YYYYWW para string legível
  const formatEpiweek = (epiweek: string) => {
    if (!epiweek || epiweek.length !== 6) return 'N/A';
    const year = epiweek.substring(0, 4);
    const week = epiweek.substring(4, 6);
    return `SE ${week}/${year}`;
  };

  // Preparar dados para gráfico de múltiplas séries
  const prepareOfficialChartData = () => {
    if (!notificadosData.data || notificadosData.data.length === 0) return [];

    // Criar mapa por semana epidemiológica
    const dataMap: Record<string, any> = {};

    notificadosData.data.forEach((m) => {
      const epiweek = m.metadata?.epiweek || '';
      if (!dataMap[epiweek]) {
        dataMap[epiweek] = { epiweek: formatEpiweek(epiweek), rawEpiweek: epiweek };
      }
      dataMap[epiweek].notificados = m.value;
    });

    confirmadosData.data?.forEach((m) => {
      const epiweek = m.metadata?.epiweek || '';
      if (dataMap[epiweek]) {
        dataMap[epiweek].confirmados = m.value;
      }
    });

    descartadosData.data?.forEach((m) => {
      const epiweek = m.metadata?.epiweek || '';
      if (dataMap[epiweek]) {
        dataMap[epiweek].descartados = m.value;
      }
    });

    return Object.values(dataMap)
      .sort((a, b) => a.rawEpiweek.localeCompare(b.rawEpiweek))
      .slice(-52); // Últimas 52 semanas
  };

  const officialChartData = prepareOfficialChartData();

  return (
    <div className="dashboard-grid">
      {/* Header com informações da fonte */}
      <section className="card" style={{ gridColumn: '1 / -1' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <h2 style={{ marginBottom: '8px', color: '#e0e0e0' }}>
              <Bug size={20} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
              Vigilância Epidemiológica - Arboviroses Recife
            </h2>
            <p style={{ fontSize: '0.85rem', color: '#b0b0b0', margin: 0 }}>
              📊 Fonte: <strong style={{ color: '#d0d0d0' }}>Portal de Dados Abertos do Recife</strong> |
              📅 Período: <strong style={{ color: '#d0d0d0' }}>2024-2025</strong> |
              🔄 Última atualização: <strong style={{ color: '#d0d0d0' }}>{dengueNotif.data?.[0]?.metadata?.epiweek ? formatEpiweek(dengueNotif.data[0].metadata.epiweek) : 'N/A'}</strong> |
              📏 Granularidade: <strong style={{ color: '#d0d0d0' }}>Semana Epidemiológica</strong>
            </p>
          </div>
        </div>
      </section>

      {/* Navegação entre Visualizações */}
      <section className="card" style={{ gridColumn: '1 / -1', padding: '12px 24px' }}>
        <div style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
          <span style={{ fontSize: '0.9rem', color: '#d0d0d0', marginRight: '8px' }}>
            Visualização:
          </span>
          <button
            onClick={() => setViewMode('oficial')}
            style={{
              padding: '8px 16px',
              borderRadius: '6px',
              border: viewMode === 'oficial' ? '2px solid #4fc3f7' : '1px solid #444',
              backgroundColor: viewMode === 'oficial' ? '#1a3a4a' : '#2a2a2a',
              color: viewMode === 'oficial' ? '#4fc3f7' : '#d0d0d0',
              cursor: 'pointer',
              fontSize: '0.85rem',
              fontWeight: viewMode === 'oficial' ? 'bold' : 'normal',
              transition: 'all 0.2s',
            }}
          >
            <BarChart3 size={16} style={{ verticalAlign: 'middle', marginRight: '6px' }} />
            Notificações (SINAN)
          </button>
          <button
            onClick={() => setViewMode('endemico')}
            style={{
              padding: '8px 16px',
              borderRadius: '6px',
              border: viewMode === 'endemico' ? '2px solid #4fc3f7' : '1px solid #444',
              backgroundColor: viewMode === 'endemico' ? '#1a3a4a' : '#2a2a2a',
              color: viewMode === 'endemico' ? '#4fc3f7' : '#d0d0d0',
              cursor: 'pointer',
              fontSize: '0.85rem',
              fontWeight: viewMode === 'endemico' ? 'bold' : 'normal',
              transition: 'all 0.2s',
            }}
          >
            <Activity size={16} style={{ verticalAlign: 'middle', marginRight: '6px' }} />
            Canal Endêmico
          </button>
        </div>
      </section>

      {/* Renderização condicional baseada no viewMode */}
      {viewMode === 'endemico' ? (
        <EndemicChannel />
      ) : (
        <>
      {/* Cards de Resumo - Última Semana Epidemiológica */}
      <section className="card">
        <h3 style={{ color: '#e0e0e0' }}>
          <Calendar size={18} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
          Dengue - Última Semana
        </h3>
        {dengueNotif.loading ? (
          <p style={{ color: '#b0b0b0' }}>Carregando...</p>
        ) : dengueNotif.data && dengueNotif.data.length > 0 ? (
          <div>
            <p style={{ fontSize: '1.8rem', fontWeight: 'bold', color: '#ff6b6b', margin: '8px 0' }}>
              {Math.round(dengueNotif.data[0].value)}
            </p>
            <p style={{ fontSize: '0.85rem', color: '#d0d0d0' }}>Casos Notificados</p>
            <p style={{ fontSize: '0.85rem', color: '#b0b0b0', marginTop: '8px' }}>
              {formatEpiweek(dengueNotif.data[0].metadata?.epiweek || '')} |
              Confirmados: <span style={{ color: '#d0d0d0' }}>{dengueConf.data?.[0] ? Math.round(dengueConf.data[0].value) : 'N/A'}</span>
            </p>
          </div>
        ) : (
          <p className="no-data" style={{ color: '#888' }}>Sem dados disponíveis</p>
        )}
      </section>

      <section className="card">
        <h3 style={{ color: '#e0e0e0' }}>
          <Calendar size={18} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
          Chikungunya - Última Semana
        </h3>
        {chikNotif.loading ? (
          <p style={{ color: '#b0b0b0' }}>Carregando...</p>
        ) : chikNotif.data && chikNotif.data.length > 0 ? (
          <div>
            <p style={{ fontSize: '1.8rem', fontWeight: 'bold', color: '#ffd93d', margin: '8px 0' }}>
              {Math.round(chikNotif.data[0].value)}
            </p>
            <p style={{ fontSize: '0.85rem', color: '#d0d0d0' }}>Casos Notificados</p>
            <p style={{ fontSize: '0.85rem', color: '#b0b0b0', marginTop: '8px' }}>
              {formatEpiweek(chikNotif.data[0].metadata?.epiweek || '')} |
              Confirmados: <span style={{ color: '#d0d0d0' }}>{chikConf.data?.[0] ? Math.round(chikConf.data[0].value) : 'N/A'}</span>
            </p>
          </div>
        ) : (
          <p className="no-data" style={{ color: '#888' }}>Sem dados disponíveis</p>
        )}
      </section>

      <section className="card">
        <h3 style={{ color: '#e0e0e0' }}>
          <Calendar size={18} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
          Zika - Última Semana
        </h3>
        {zikaNotif.loading ? (
          <p style={{ color: '#b0b0b0' }}>Carregando...</p>
        ) : zikaNotif.data && zikaNotif.data.length > 0 ? (
          <div>
            <p style={{ fontSize: '1.8rem', fontWeight: 'bold', color: '#6bcf7f', margin: '8px 0' }}>
              {Math.round(zikaNotif.data[0].value)}
            </p>
            <p style={{ fontSize: '0.85rem', color: '#d0d0d0' }}>Casos Notificados</p>
            <p style={{ fontSize: '0.85rem', color: '#b0b0b0', marginTop: '8px' }}>
              {formatEpiweek(zikaNotif.data[0].metadata?.epiweek || '')} |
              Confirmados: <span style={{ color: '#d0d0d0' }}>{zikaConf.data?.[0] ? Math.round(zikaConf.data[0].value) : 'N/A'}</span>
            </p>
          </div>
        ) : (
          <p className="no-data" style={{ color: '#888' }}>Sem dados disponíveis</p>
        )}
      </section>

      {/* Gráfico de Série Temporal */}
      <section className="card chart-card" style={{ gridColumn: '1 / -1' }}>
        <div className="chart-header">
          <h2 style={{ color: '#e0e0e0' }}>
            <TrendingUp size={20} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
            Evolução por Semana Epidemiológica - {DISEASES[selectedDisease].name}
          </h2>
          <div className="indicator-selectors">
            <div className="selector-group">
              <label htmlFor="disease" style={{ color: '#d0d0d0' }}>Doença:</label>
              <select
                id="disease"
                value={selectedDisease}
                onChange={(e) => setSelectedDisease(e.target.value as DiseaseType)}
                style={{
                  backgroundColor: '#2a2a2a',
                  color: '#e0e0e0',
                  border: '1px solid #444',
                  padding: '4px 8px',
                  borderRadius: '4px'
                }}
              >
                {Object.entries(DISEASES).map(([key, { name }]) => (
                  <option key={key} value={key} style={{ backgroundColor: '#2a2a2a', color: '#e0e0e0' }}>
                    {name}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {notificadosData.loading ? (
          <div className="loading" style={{ color: '#b0b0b0' }}>Carregando gráfico...</div>
        ) : notificadosData.error ? (
          <div className="error" style={{ color: '#ff6b6b' }}>Erro ao carregar gráfico: {notificadosData.error}</div>
        ) : officialChartData.length === 0 ? (
          <div className="error" style={{ color: '#ffa726' }}>
            Nenhum dado oficial disponível para {DISEASES[selectedDisease].name}.
            Execute o pipeline do Portal Recife primeiro.
          </div>
        ) : (
          <ResponsiveContainer width="100%" height={400}>
            <LineChart
              data={officialChartData}
              margin={{ top: 5, right: 30, left: 20, bottom: 60 }}
            >
              <CartesianGrid stroke="#2c3a4f" vertical={false} />
              <XAxis
                dataKey="epiweek"
                stroke="#b0b0b0"
                style={{ fontSize: '0.75rem', fill: '#b0b0b0' }}
                angle={-45}
                textAnchor="end"
                height={80}
              />
              <YAxis
                stroke="#b0b0b0"
                style={{ fontSize: '0.75rem', fill: '#b0b0b0' }}
                label={{
                  value: 'Casos',
                  angle: -90,
                  position: 'insideLeft',
                  fill: '#b0b0b0',
                }}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#1a1a1a',
                  border: '1px solid #444',
                  borderRadius: '8px',
                }}
                labelStyle={{ color: '#e0e0e0' }}
                itemStyle={{ color: '#d0d0d0' }}
              />
              <Legend wrapperStyle={{ color: '#d0d0d0' }} />
              <Line
                type="linear" isAnimationActive={false}
                dataKey="notificados"
                stroke={METRICS.casos_notificados.color}
                strokeWidth={2}
                dot={false}
                name="Notificados"
              />
              <Line
                type="linear" isAnimationActive={false}
                dataKey="confirmados"
                stroke={METRICS.casos_confirmados.color}
                strokeWidth={2}
                dot={false}
                name="Confirmados"
              />
              <Line
                type="linear" isAnimationActive={false}
                dataKey="descartados"
                stroke={METRICS.casos_descartados.color}
                strokeWidth={2}
                dot={false}
                name="Descartados"
              />
            </LineChart>
          </ResponsiveContainer>
        )}

        <p style={{ fontSize: '0.75rem', color: '#888', marginTop: '12px', textAlign: 'center' }}>
          <AlertCircle size={14} style={{ verticalAlign: 'middle' }} />
          {' '}Dados oficiais do Portal de Dados Abertos do Recife. Atualização trimestral.
        </p>
      </section>
        </>
      )}
    </div>
  );
};
