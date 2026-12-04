export interface Measurement {
  id: number;
  value: number;
  unit: string;
  reference_time: string;
  collected_at: string;
  source_name: string;
  indicator_code: string;
  indicator_name: string;
  territory_name?: string;
  metadata?: any;
}

export interface SourceStatus {
  source_id: number;
  source_name: string;
  provider?: string;
  source_type?: string;
  update_frequency?: string;
  active: boolean;
  last_run?: string;
  last_finished?: string;
  last_status?: string;
  last_error?: string;
  last_processed_records: number;
  success_runs: number;
  error_runs: number;
  total_measurements: number;
  last_success?: string;
  latest_measurement_time?: string;
}

export interface PipelineRun {
  id: string;
  source_id: number;
  started_at: string;
  finished_at?: string;
  status: 'running' | 'success' | 'error';
  raw_records: number;
  processed_records: number;
  error_records: number;
  error_message?: string;
  duration_seconds?: number;
}

export interface HealthStatus {
  status: 'healthy' | 'unhealthy';
  postgres?: string;
  mongodb?: string;
  error?: string;
}

export interface Territory {
  id: number;
  code: string;
  name: string;
  type: string;
  latitude?: number;
  longitude?: number;
  parent_id?: number;
  metadata?: any;
}

export interface Indicator {
  id: number;
  code: string;
  name: string;
  category: string;
  unit: string;
  description?: string;
}
