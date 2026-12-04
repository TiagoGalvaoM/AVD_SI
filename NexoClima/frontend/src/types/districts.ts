import type { Tier } from './correlation';

export type DistrictDisease = 'dengue' | 'chikungunya' | 'zika';
export type DistrictVar = 'rain_4w' | 'heavy_days' | 'temp' | 'temp_max';

export interface DistrictClimateStat {
  rho: number;
  lag: number;
  p: number | null;
  q: number | null;
  tier: Tier;
  rho_partial: number | null;
  tier_partial: Tier | null;
  profile: number[];
}

export interface DistrictRow {
  code: string; // código SINAN ou 'all'
  ds_number: number | null;
  label: string;
  notified: number;
  confirmed: number | null;
  share: number | null;
  peak_week: number | null;
  climate: Partial<Record<DistrictVar, DistrictClimateStat>>;
  annual: {
    years: Record<string, number>;
    rain?: { rho: number; p: number; n: number };
    temp?: { rho: number; p: number; n: number };
  };
}

export interface DistrictRainNow {
  stations: number;
  rain_24h_mean: number | null;
  rain_24h_max: number | null;
  rain_72h_mean: number | null;
  rain_72h_max: number | null;
}

export interface DistrictAnalysis {
  disease: DistrictDisease;
  label: string;
  generated_at: string;
  coverage: { first_week: string; last_week: string; weeks: number };
  variables: { key: DistrictVar; label: string; unit: string }[];
  alpha: number;
  districts: DistrictRow[];
  weekly: ({ week_start: string } & Record<string, number | null>)[];
  current_rain: {
    stations: { name: string; lat: number; lon: number; ds_number: number | null; at: string; rain_24h?: number; rain_72h?: number }[];
    districts: Record<string, DistrictRainNow>;
  };
  summary: string[];
}
