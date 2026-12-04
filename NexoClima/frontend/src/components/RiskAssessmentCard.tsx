import { AlertTriangle, FileText } from 'lucide-react';
import { useRiskAssessment } from '../hooks/useRiskAssessment';
import './RiskAssessmentCard.css';

export const RiskAssessmentCard = () => {
  const { data, loading, error } = useRiskAssessment();

  if (loading) {
    return <div className="loading">Carregando avaliação...</div>;
  }

  if (error) {
    return <div className="error">Erro ao carregar avaliação: {error}</div>;
  }

  if (!data) {
    return <div className="error">Nenhuma avaliação disponível</div>;
  }

  const { overall_risk, assessment_time } = data;

  // Mapeamento de labels para nomenclatura não-crítica
  const getLevelDescription = (label: string): string => {
    const descriptions: Record<string, string> = {
      low: 'Nível Baixo',
      moderate: 'Nível Moderado',
      high: 'Nível Alto',
      very_high: 'Nível Muito Alto',
    };
    return descriptions[label] || 'Nível Indeterminado';
  };

  return (
    <div className="risk-assessment-card">
      {/* Aviso experimental */}
      <div className="experimental-warning">
        <AlertTriangle size={16} style={{ verticalAlign: 'middle', marginRight: '6px' }} />
        Classificação Experimental - Critérios em fase de validação
      </div>

      {/* Nível Indicativo */}
      <div className="risk-level-display" style={{ borderColor: overall_risk.color }}>
        <div className="risk-icon" style={{ fontSize: '3rem' }}>
          {overall_risk.icon}
        </div>
        <div className="risk-info">
          <h3 style={{ color: overall_risk.color }}>
            {getLevelDescription(overall_risk.label)}
          </h3>
          <p className="level-subtitle">Classificação Indicativa</p>
          <div className="risk-score">
            <span>Score: </span>
            <strong style={{ color: overall_risk.color }}>{overall_risk.score.toFixed(0)}</strong>
            <span> / 100</span>
          </div>
        </div>
      </div>

      {/* Barra de Risco Visual */}
      <div className="risk-bar">
        <div
          className="risk-bar-fill"
          style={{
            width: `${overall_risk.score}%`,
            backgroundColor: overall_risk.color,
          }}
        />
      </div>

      {/* Observações */}
      <div className="recommendations">
        <h4><FileText size={16} style={{ verticalAlign: 'middle', marginRight: '6px' }} />Observações:</h4>
        <ul>
          <li>Esta classificação utiliza critérios em fase experimental</li>
          <li>Thresholds não foram validados tecnicamente</li>
          <li>Não representa avaliação oficial de risco operacional</li>
          <li>Consulte fontes oficiais para decisões críticas</li>
        </ul>
      </div>

      {/* Timestamp */}
      <div className="assessment-time">
        <small>
          Última avaliação: {new Date(assessment_time).toLocaleString('pt-BR')}
        </small>
      </div>
    </div>
  );
};
