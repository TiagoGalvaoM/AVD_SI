import type { Disease } from './climateHealth';

export type VariableKey = 'rain' | 'rain_4w' | 'heavy_days' | 'temp' | 'temp_max' | 'humidity';
export type Tier = 'significativa' | 'indicio' | 'nao_significativa';

export interface CorrVariable {
  key: VariableKey;
  label: string;
  unit: string;
  group: 'chuva' | 'temperatura' | 'umidade';
  log: boolean;
}

export interface CorrCell {
  variable: VariableKey;
  lag: number;
  n?: number;
  rho_raw: number | null;
  p_raw: number | null;
  q_raw?: number;
  sig_raw?: boolean;
  n_eff_raw: number | null;
  rho_adj: number | null;
  p_adj: number | null;
  q_adj?: number;
  sig_adj?: boolean;
  n_eff_adj: number | null;
}

export interface CorrBest {
  lag_adj: number;
  rho_adj: number;
  q_adj: number | null;
  p_adj: number | null;
  n_eff_adj: number | null;
  sig_adj: boolean;
  tier_adj: Tier;
  lag_raw: number;
  rho_raw: number;
  q_raw: number | null;
  p_raw: number | null;
  sig_raw: boolean;
}

export type CorrWeekly = { week_start: string; cases: number | null; cases_a: number | null } & Partial<
  Record<VariableKey | `${VariableKey}_a`, number | null>
>;

export interface AnnualRow {
  year: number;
  cases: number | null;
  rain?: number | null;
  heavy_days?: number | null;
  temp?: number | null;
  temp_max?: number | null;
  humidity?: number | null;
}

export interface PartialWeekly {
  variable: VariableKey;
  lag: number;
  controls: { variable: VariableKey; lag: number }[];
  rho: number;
  p: number;
  rho_partial: number;
  p_partial: number;
  q_partial: number;
  n: number;
  n_eff: number;
  tier: Tier;
  retained: number | null;
}

export interface PartialAnnual {
  control: VariableKey;
  rho: number;
  p: number;
  rho_partial: number;
  p_partial: number;
  n: number;
  retained: number | null;
}

export interface CorrelationAnalysis {
  disease: Disease;
  label: string;
  cases_label: string;
  generated_at: string;
  coverage: { first_week: string; last_week: string; weeks: number };
  variables: CorrVariable[];
  max_lag: number;
  alpha: number;
  cells: CorrCell[];
  best: Partial<Record<VariableKey, CorrBest>>;
  annual: AnnualRow[];
  annual_correlation: Partial<Record<VariableKey, { rho: number; p: number; n: number }>>;
  annual_rain_temp_rho: number | null;
  weekly: CorrWeekly[];
  summary: string[];
  partial: {
    weekly: PartialWeekly[];
    weekly_rain_temp_rho: number | null;
    annual: Partial<Record<'rain' | 'heavy_days' | 'temp', PartialAnnual>>;
  };
  partial_summary: string[];
}

export interface CorrelationOverview {
  diseases: { key: Disease; label: string }[];
  variables: { key: VariableKey; label: string; unit: string; group: string }[];
  rows: ({ disease: Disease; label: string; variable: VariableKey; rho_partial: number | null; tier_partial: Tier | null } & CorrBest)[];
  annual: { disease: Disease; variable: VariableKey; rho: number; p: number; n: number }[];
  partial_annual: ({ disease: Disease } & Partial<Record<'rain' | 'heavy_days' | 'temp', PartialAnnual>>)[];
}
