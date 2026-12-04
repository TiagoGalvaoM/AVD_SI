"""
Schemas Pydantic para Classificações de Risco.
"""
from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field


class ClassificationBase(BaseModel):
    """Base schema para classificação."""

    classification_type: str = Field(..., description="Tipo de classificação (ex: 'rainfall_risk', 'health_risk')")
    label: str = Field(..., description="Label da classificação (ex: 'low', 'moderate', 'high', 'very_high')")
    score: Optional[float] = Field(None, description="Score numérico da classificação (0-100)")
    rule_version: Optional[str] = Field(None, description="Versão das regras de classificação")
    metadata: Optional[Dict[str, Any]] = Field(None, description="Metadados adicionais da classificação")


class ClassificationCreate(ClassificationBase):
    """Schema para criar uma nova classificação."""

    measurement_id: int = Field(..., description="ID da medição associada")


class ClassificationResponse(ClassificationBase):
    """Schema para resposta de classificação."""

    id: int
    measurement_id: int
    classified_at: datetime

    class Config:
        from_attributes = True


class ClassificationWithMeasurement(ClassificationResponse):
    """Schema de classificação com dados da medição associada."""

    measurement_value: float
    measurement_unit: str
    indicator_code: str
    indicator_name: str
    reference_time: datetime
    source_name: str
    territory_name: Optional[str] = None


class RiskLevel(BaseModel):
    """Schema para nível de risco consolidado."""

    label: str = Field(..., description="Label do risco (low, moderate, high, very_high)")
    score: float = Field(..., description="Score numérico (0-100)")
    description: str = Field(..., description="Descrição do nível de risco")
    color: str = Field(..., description="Cor para visualização (hex)")
    icon: str = Field(..., description="Ícone para visualização")


class RiskAssessment(BaseModel):
    """Schema para avaliação de risco completa."""

    territory_code: Optional[str] = None
    territory_name: Optional[str] = None
    assessment_time: datetime
    overall_risk: RiskLevel
    indicators: List[Dict[str, Any]] = Field(
        ..., description="Lista de indicadores que contribuem para o risco"
    )
    recommendations: List[str] = Field(..., description="Recomendações baseadas no risco")
    metadata: Optional[Dict[str, Any]] = None


class RiskStatistics(BaseModel):
    """Schema para estatísticas de risco agregadas."""

    period_start: datetime
    period_end: datetime
    total_assessments: int
    risk_distribution: Dict[str, int] = Field(
        ..., description="Distribuição de níveis de risco (low: X, moderate: Y, etc)"
    )
    average_score: float
    max_score: float
    min_score: float
    trending_up: bool = Field(..., description="Se o risco está aumentando")
