export type Disease = 'dengue' | 'chikungunya' | 'zika' | 'leptospirose';
export type ModelVariant = 'base' | 'rain' | 'temp' | 'both';
export type RiskLevel = 'baixo' | 'esperado' | 'alerta' | 'epidemia' | 'indefinido';
export type Scenario = 'seco' | 'normal' | 'chuvoso';

export interface WeeklyPoint {
  week_start: string;
  cases: number | null;
  cases_lower: number | null;
  cases_upper: number | null;
  notified: number | null;
  confirmed?: number | null;
  flood?: number | null;
  rain_mm: number | null;
  temp_c: number | null;
  alert_level: number | null;
}

export interface LagPoint {
  lag_weeks: number;
  rho: number;
  p_value: number;
  rho_adjusted: number;
  p_value_adjusted: number;
  n: number;
}

export interface SeasonalPoint {
  week: number;
  cases_p25: number | null;
  cases_median: number | null;
  cases_p75: number | null;
  rain_median: number | null;
  rain_p25: number | null;
  rain_p75: number | null;
  cases_current: number | null;
  rain_current: number | null;
  cases_previous: number | null;
  temp_median?: number | null;
  temp_current?: number | null;
}

export interface ProjectionPoint {
  horizon: number;
  week_start: string;
  cases: number;
  lower: number;
  upper: number;
  rain_accumulated_mm: number | null;
  risk: RiskLevel;
  endemic_q1: number | null;
  endemic_q2: number | null;
  endemic_q3: number | null;
  risk_window_sum?: number;
  risk_window_q3?: number | null;
}

export interface RainWeek {
  week_start: string;
  observed_days: number;
  observed_rain_mm: number | null;
  known_days: number;
  known_rain_mm: number | null;
  climatology_mm: Record<Scenario, number | null> | null;
}

export interface ModelHorizon {
  horizon: number;
  mae_persistence: number;
  mae_base: number;
  mae_rain: number;
  mae_temp: number;
  mae_both: number;
  n: number;
}

export interface ClimateHealthAnalysis {
  disease: Disease;
  label: string;
  cases_label: string;
  generated_at: string;
  coverage: {
    first_week: string;
    last_week: string;
    weeks: number;
    rain_last_day: string;
    rain_last_observed_day: string;
    stale: boolean;
    dropped_recent_weeks: number;
  };
  series: WeeklyPoint[];
  lag_profile: LagPoint[];
  lag_window: number;
  best_lag: LagPoint;
  seasonal_profile: SeasonalPoint[];
  model: {
    mode: 'autoregressive' | 'climate_driven';
    chosen: ModelVariant;
    uses_rain: boolean;
    uses_temp: boolean;
    improvement_pct: Record<Exclude<ModelVariant, 'base'>, number>;
    rain_improvement_pct: number;
    backtest_start: string;
    baseline_label: string;
    horizons: ModelHorizon[];
    rain_sensitivity:
      | { horizon_weeks: number; wet_50pct_change: number; dry_50pct_change: number; temp_plus1_change: number }
      | Record<string, never>;
    transmission_months: number[] | null;
  };
  flood_contact_pct: number | null;
  projection: {
    origin_week: string;
    mode: 'autoregressive' | 'climate_driven';
    risk_window: number;
    scenarios: Record<Scenario, ProjectionPoint[]>;
    rain_weeks: RainWeek[];
  } | null;
  summary: string[];
  sources: { name: string; field: string; url: string }[];
}
