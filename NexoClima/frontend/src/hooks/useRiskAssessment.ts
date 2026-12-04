import { useState, useEffect } from 'react';

export interface RiskLevel {
  label: string;
  score: number;
  description: string;
  color: string;
  icon: string;
}

export interface RiskAssessment {
  territory_code: string | null;
  territory_name: string | null;
  assessment_time: string;
  overall_risk: RiskLevel;
  indicators: any[];
  recommendations: string[];
  metadata?: Record<string, any>;
}

const API_BASE = '/api/v1';

export const useRiskAssessment = (territoryCode?: string) => {
  const [data, setData] = useState<RiskAssessment | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchData = async () => {
      try {
        setLoading(true);
        setError(null);

        const params = new URLSearchParams();
        if (territoryCode) {
          params.append('territory_code', territoryCode);
        }

        const url = `${API_BASE}/risk/assessment${params.toString() ? '?' + params.toString() : ''}`;
        const response = await fetch(url);

        if (!response.ok) {
          throw new Error(`HTTP error! status: ${response.status}`);
        }

        const result = await response.json();
        setData(result);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Erro ao buscar avaliação de risco');
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, [territoryCode]);

  return { data, loading, error };
};

export const useRiskLevels = () => {
  const [data, setData] = useState<RiskLevel[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchData = async () => {
      try {
        setLoading(true);
        setError(null);

        const response = await fetch(`${API_BASE}/risk/levels`);

        if (!response.ok) {
          throw new Error(`HTTP error! status: ${response.status}`);
        }

        const result = await response.json();
        setData(result);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Erro ao buscar níveis de risco');
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, []);

  return { data, loading, error };
};
