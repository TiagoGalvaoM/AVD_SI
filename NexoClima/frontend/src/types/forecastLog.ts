import type { Disease, RiskLevel } from './climateHealth';

export type ForecastStatus = 'avaliada' | 'provisoria' | 'aguardando';

export interface ForecastLogPoint {
  origin_week: string;
  target_week: string;
  horizon: number;
  issued_at: string | null;
  variant: string;
  cases: number;
  lower: number | null;
  upper: number | null;
  risk: RiskLevel | null;
  observed: number | null;
  status: ForecastStatus;
  error: number | null;
  in_band: boolean | null;
  risk_observed: RiskLevel | null;
}

export interface ForecastMetrics {
  n: number;
  mae: number | null;
  bias: number | null;
  coverage80: number | null;
  risk_hit: number | null;
  alarm_detected: number | null;
  n_alarm: number;
}

export interface ForecastLogEvaluation {
  disease: Disease;
  label: string;
  cases_label: string;
  mode: 'autoregressive' | 'climate_driven';
  last_week: string;
  settle_weeks: number;
  first_issue: string | null;
  issues: number;
  mae_backtest_overall: number | null;
  points: ForecastLogPoint[];
  overall: ForecastMetrics;
  by_horizon: (ForecastMetrics & { horizon: number; mae_backtest: number | null })[];
  counts: Record<ForecastStatus, number>;
}
