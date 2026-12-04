import { useState } from 'react';
import { XCircle, Clock, CheckCircle, HelpCircle, Circle, Cloud, Bug, Waves, Radio, BarChart3, ChevronDown, ChevronRight, AlertTriangle } from 'lucide-react';
import { useSourcesStatus } from '../hooks/useSourcesStatus';
import { SourceStatus as SourceStatusType } from '../types';

export const SourcesStatus = () => {
  const { data, loading, error } = useSourcesStatus();
  const [expandedSource, setExpandedSource] = useState<number | null>(null);

  if (loading) {
    return <div className="loading">Carregando status...</div>;
  }

  if (error) {
    return <div className="error">Erro: {error}</div>;
  }

  const formatDateTime = (dateString?: string) => {
    if (!dateString) return 'Nunca';
    const date = new Date(dateString);
    return date.toLocaleString('pt-BR', {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  const getStatusBadge = (source: SourceStatusType) => {
    // Se a última execução falhou, mostrar erro mesmo que haja medições
    if (source.last_status === 'error') {
      return (
        <span className="status-badge status-error" title={source.last_error || 'Erro desconhecido'}>
          <XCircle size={14} /> ERRO
        </span>
      );
    }

    if (source.last_status === 'running') {
      return <span className="status-badge status-running"><Clock size={14} /> EM EXECUÇÃO</span>;
    }

    if (source.last_status === 'success') {
      return <span className="status-badge status-success"><CheckCircle size={14} /> SUCESSO</span>;
    }

    return <span className="status-badge status-unknown"><HelpCircle size={14} /> DESCONHECIDO</span>;
  };

  const getAvailabilityBadge = (source: SourceStatusType) => {
    if (!source.active) {
      return <span className="availability-badge inactive"><Circle size={14} fill="#f44336" stroke="#f44336" /> Inativa</span>;
    }

    if (!source.last_run) {
      return <span className="availability-badge no-data"><Circle size={14} fill="#9e9e9e" stroke="#9e9e9e" /> Sem execuções</span>;
    }

    if (source.last_status === 'success' && source.total_measurements > 0) {
      return <span className="availability-badge available"><Circle size={14} fill="#4caf50" stroke="#4caf50" /> Disponível</span>;
    }

    if (source.last_status === 'error') {
      return <span className="availability-badge error"><Circle size={14} fill="#f44336" stroke="#f44336" /> Com falhas</span>;
    }

    return <span className="availability-badge warning"><Circle size={14} fill="#ff9800" stroke="#ff9800" /> Aguardando dados</span>;
  };

  const getSourceIcon = (name: string) => {
    if (name.toLowerCase().includes('meteo')) return <Cloud size={24} />;
    if (name.toLowerCase().includes('dengue') || name.toLowerCase().includes('info')) return <Bug size={24} />;
    if (name.toLowerCase().includes('apac')) return <Waves size={24} />;
    if (name.toLowerCase().includes('cemaden')) return <Radio size={24} />;
    return <BarChart3 size={24} />;
  };

  const toggleExpand = (sourceId: number) => {
    setExpandedSource(expandedSource === sourceId ? null : sourceId);
  };

  return (
    <div className="sources-status-container">
      {data.map((source) => (
        <div key={source.source_id} className="source-card">
          {/* Header */}
          <div className="source-header" onClick={() => toggleExpand(source.source_id)}>
            <div className="source-title">
              <span className="source-icon">{getSourceIcon(source.source_name)}</span>
              <div>
                <h3>{source.source_name}</h3>
                {source.provider && <p className="source-provider">{source.provider}</p>}
              </div>
            </div>

            <div className="source-badges">
              {getAvailabilityBadge(source)}
              {getStatusBadge(source)}
            </div>

            <button className="expand-btn">
              {expandedSource === source.source_id ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
            </button>
          </div>

          {/* Quick Stats */}
          <div className="source-quick-stats">
            <div className="stat-item">
              <span className="stat-label">Medições:</span>
              <span className="stat-value">{source.total_measurements.toLocaleString('pt-BR')}</span>
            </div>
            <div className="stat-item">
              <span className="stat-label">Última Coleta:</span>
              <span className="stat-value">{formatDateTime(source.last_run)}</span>
            </div>
            <div className="stat-item">
              <span className="stat-label">Última Medição:</span>
              <span className="stat-value">{formatDateTime(source.latest_measurement_time)}</span>
            </div>
          </div>

          {/* Expanded Details */}
          {expandedSource === source.source_id && (
            <div className="source-details">
              <div className="details-grid">
                <div className="detail-item">
                  <strong>Tipo:</strong> {source.source_type || 'N/A'}
                </div>
                <div className="detail-item">
                  <strong>Frequência:</strong> {source.update_frequency || 'N/A'}
                </div>
                <div className="detail-item">
                  <strong>Última Execução Iniciada:</strong> {formatDateTime(source.last_run)}
                </div>
                <div className="detail-item">
                  <strong>Última Execução Finalizada:</strong> {formatDateTime(source.last_finished)}
                </div>
                <div className="detail-item">
                  <strong>Registros Processados (última):</strong> {source.last_processed_records}
                </div>
                <div className="detail-item">
                  <strong>Execuções com Sucesso:</strong>{' '}
                  <span className="success-count">{source.success_runs}</span>
                </div>
                <div className="detail-item">
                  <strong>Execuções com Erro:</strong>{' '}
                  <span className="error-count">{source.error_runs}</span>
                </div>
                <div className="detail-item">
                  <strong>Taxa de Sucesso:</strong>{' '}
                  {source.success_runs + source.error_runs > 0
                    ? `${((source.success_runs / (source.success_runs + source.error_runs)) * 100).toFixed(1)}%`
                    : 'N/A'}
                </div>
              </div>

              {source.last_error && (
                <div className="error-message">
                  <strong><AlertTriangle size={16} style={{ verticalAlign: 'middle', marginRight: '4px' }} />Último Erro:</strong>
                  <pre>{source.last_error}</pre>
                </div>
              )}
            </div>
          )}
        </div>
      ))}
    </div>
  );
};
