import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, TrendingUp, Calendar, Info } from 'lucide-react';
import { useFilters } from '../contexts/FilterContext';

interface Anomaly {
  indicator_code: string;
  indicator_name: string;
  indicator_unit: string;
  timestamp: string;
  value: number;
  unit: string;
  magnitude: number;
  severity: 'baixa' | 'moderada' | 'alta' | 'crítica';
  z_score: number | null;
  reference_mean: number;
  reference_std: number;
  end: string;
  count: number;
  period_label: 'dias' | 'semanas';
  percentile: number;
  reference_label: string;
  direction?: 'acima' | 'abaixo';
}

interface AnomalySummary {
  period_days: number;
  period_start: string;
  period_end: string;
  method: string;
  total_analyzed_indicators: number;
  total_anomalies_found: number;
  total_anomalous_values: number;
  significant_anomalies_count: number;
  significant_anomalies: Anomaly[];
  summary: Record<string, number>;
  severity_distribution: {
    crítica: number;
    alta: number;
    moderada: number;
  };
}

export const AnomalyAnalysis = () => {
  const [anomalies, setAnomalies] = useState<AnomalySummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const { filters } = useFilters();
  const endDate = filters.endDate ?? new Date().toISOString().slice(0, 10);
  const startDate = filters.startDate ?? new Date(Date.now() - 90 * 864e5).toISOString().slice(0, 10);

  const fetchAnomalies = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);

      // Calcular dias do período
      const start = new Date(startDate);
      const end = new Date(endDate);
      const daysBack = Math.ceil((end.getTime() - start.getTime()) / (1000 * 60 * 60 * 24));

      const response = await fetch(
        `/api/v1/anomalies/summary?days_back=${daysBack}`
      );

      if (!response.ok) {
        throw new Error('Erro ao buscar anomalias');
      }

      const data = await response.json();
      setAnomalies(data);
    } catch (err) {
      console.error('Error fetching anomalies:', err);
      setError('Erro ao carregar análise de anomalias');
    } finally {
      setLoading(false);
    }
  }, [startDate, endDate]);

  useEffect(() => {
    fetchAnomalies();
  }, [fetchAnomalies]);


  const getSeverityColor = (severity: string) => {
    switch (severity) {
      case 'crítica':
        return '#dc2626';
      case 'alta':
        return '#ea580c';
      case 'moderada':
        return '#f59e0b';
      default:
        return '#3b82f6';
    }
  };

  const getSeverityIcon = (severity: string) => {
    return <AlertTriangle size={18} style={{ color: getSeverityColor(severity) }} />;
  };

  const formatDay = (iso: string) =>
    new Date(iso.slice(0, 10) + 'T12:00:00').toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: '2-digit' });


  if (loading) {
    return (
      <div style={{ padding: '2rem', textAlign: 'center' }}>
        <p>Carregando análise de anomalias...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div style={{ padding: '2rem', color: '#dc2626' }}>
        <AlertTriangle size={20} /> {error}
      </div>
    );
  }

  if (!anomalies) {
    return null;
  }

  return (
    <div className="anomaly-analysis">
      {/* Resumo Executivo */}
      <div className="anomaly-summary">
        <div className="summary-cards">
          <div className="summary-card">
            <div className="summary-icon" style={{ backgroundColor: 'rgba(51,140,237,0.15)' }}>
              <Calendar size={24} style={{ color: '#3b82f6' }} />
            </div>
            <div className="summary-content">
              <div className="summary-label">Período Analisado</div>
              <div className="summary-value">{anomalies.period_days} dias</div>
            </div>
          </div>

          <div className="summary-card">
            <div className="summary-icon" style={{ backgroundColor: 'rgba(251,179,21,0.15)' }}>
              <TrendingUp size={24} style={{ color: '#f59e0b' }} />
            </div>
            <div className="summary-content">
              <div className="summary-label">Episódios anômalos</div>
              <div className="summary-value">{anomalies.total_anomalies_found}</div>
            </div>
          </div>

          <div className="summary-card">
            <div className="summary-icon" style={{ backgroundColor: 'rgba(220,60,61,0.15)' }}>
              <AlertTriangle size={24} style={{ color: '#dc2626' }} />
            </div>
            <div className="summary-content">
              <div className="summary-label">Dias/semanas fora do normal</div>
              <div className="summary-value">{anomalies.total_anomalous_values}</div>
            </div>
          </div>
        </div>

        {/* Distribuição por Severidade */}
        <div className="severity-distribution">
          <h3>Distribuição por Severidade</h3>
          <div className="severity-bars">
            <div className="severity-bar">
              <span className="severity-label">Crítica</span>
              <div className="severity-bar-container">
                <div
                  className="severity-bar-fill"
                  style={{
                    width: `${(anomalies.severity_distribution.crítica / anomalies.significant_anomalies_count) * 100}%`,
                    backgroundColor: '#dc2626',
                  }}
                />
              </div>
              <span className="severity-count">{anomalies.severity_distribution.crítica}</span>
            </div>

            <div className="severity-bar">
              <span className="severity-label">Alta</span>
              <div className="severity-bar-container">
                <div
                  className="severity-bar-fill"
                  style={{
                    width: `${(anomalies.severity_distribution.alta / anomalies.significant_anomalies_count) * 100}%`,
                    backgroundColor: '#ea580c',
                  }}
                />
              </div>
              <span className="severity-count">{anomalies.severity_distribution.alta}</span>
            </div>

            <div className="severity-bar">
              <span className="severity-label">Moderada</span>
              <div className="severity-bar-container">
                <div
                  className="severity-bar-fill"
                  style={{
                    width: `${(anomalies.severity_distribution.moderada / anomalies.significant_anomalies_count) * 100}%`,
                    backgroundColor: '#f59e0b',
                  }}
                />
              </div>
              <span className="severity-count">{anomalies.severity_distribution.moderada}</span>
            </div>
          </div>
        </div>
      </div>

      {/* Informação sobre o Método */}
      <div className="method-info">
        <Info size={16} />
        <span>
          Comparação com a <strong>mesma época dos anos anteriores</strong> (desde 2015, janela de ±15 dias).
          Chuva: dia ≥ P95 da época e ≥ 10 mm · Temperatura: ≥ 2 desvios da média da época ·
          Casos: semana ≥ P90 das mesmas semanas. Crítica = acima do máximo já registrado na época
          (temperatura: ≥ 3 desvios). Dias seguidos formam um episódio.
        </span>
      </div>

      {/* Lista de Anomalias Significativas */}
      {anomalies.significant_anomalies.length > 0 ? (
        <div className="anomalies-list">
          <h3>
            <AlertTriangle size={20} style={{ verticalAlign: 'middle', marginRight: '8px' }} />
            Anomalias Significativas Detectadas
          </h3>

          <div className="anomalies-table">
            <div className="anomalies-header">
              <div>Indicador</div>
              <div>Período</div>
              <div>Pico</div>
              <div>Normal da época</div>
              <div>Duração</div>
              <div>Severidade</div>
            </div>

            {anomalies.significant_anomalies.map((anomaly, idx) => (
              <div key={idx} className="anomaly-row">
                <div className="anomaly-indicator">{anomaly.indicator_name}</div>
                <div className="anomaly-timestamp">
                  {formatDay(anomaly.timestamp)}
                  {anomaly.count > 1 && ` – ${formatDay(anomaly.end)}`}
                </div>
                <div className="anomaly-value">
                  <strong>{anomaly.value.toLocaleString('pt-BR', { maximumFractionDigits: 1 })}</strong> {anomaly.unit}
                </div>
                <div className="anomaly-reference">
                  {anomaly.reference_label}
                </div>
                <div className="anomaly-zscore">
                  {anomaly.count} {anomaly.count === 1 ? anomaly.period_label.slice(0, -1) : anomaly.period_label}
                  {anomaly.direction && ` · ${anomaly.direction}`}
                </div>
                <div className="anomaly-severity">
                  {getSeverityIcon(anomaly.severity)}
                  <span
                    style={{
                      color: getSeverityColor(anomaly.severity),
                      fontWeight: 600,
                      marginLeft: '6px',
                    }}
                  >
                    {anomaly.severity}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="no-anomalies">
          <Info size={48} style={{ color: '#10b981', marginBottom: '1rem' }} />
          <h3>Nenhuma Anomalia Significativa Detectada</h3>
          <p>Todos os indicadores apresentam valores dentro do esperado no período analisado.</p>
        </div>
      )}

      <div className="interpretation">
        <h4>Episódios por indicador</h4>
        <p>
          {Object.entries(anomalies.summary)
            .map(([name, n]) => `${name}: ${n}`)
            .join(' · ')}
        </p>
      </div>
    </div>
  );
};
