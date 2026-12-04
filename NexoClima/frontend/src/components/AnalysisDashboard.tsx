import { AnomalyAnalysis } from './AnomalyAnalysis';
import './AnalysisDashboard.css';

/** Anomalias: valores fora do normal para a época. A correlação clima × doenças tem tela própria. */
export const AnalysisDashboard = () => (
  <div className="analysis-dashboard">
    <AnomalyAnalysis />
  </div>
);
