"""
Serviço de Classificação Determinística de Risco.

Este serviço implementa regras determinísticas para classificar medições
em níveis de risco. As regras são baseadas em thresholds configuráveis.

IMPORTANTE: Thresholds NÃO devem ser fixos. Serão configuráveis via API
no futuro. Por enquanto, estrutura preparada mas valores placeholder.
"""
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc
from app.domain.models import Classification, Measurement, Indicator, Territory
from app.schemas.classification import (
    ClassificationResponse,
    RiskLevel,
    RiskAssessment,
    RiskStatistics,
)
from app.core.logging import get_logger

logger = get_logger(__name__)


class ClassificationService:
    """Serviço para classificação de risco determinística."""

    # Versão das regras de classificação
    RULE_VERSION = "experimental-v1"
    RULE_SOURCE = "placeholder"
    VALIDATED = False

    # Mapeamento de níveis de risco para visualização
    RISK_LEVELS: Dict[str, RiskLevel] = {
        "low": RiskLevel(
            label="low",
            score=25.0,
            description="Risco Baixo - Situação sob controle",
            color="#4CAF50",
            icon="●",
        ),
        "moderate": RiskLevel(
            label="moderate",
            score=50.0,
            description="Risco Moderado - Atenção necessária",
            color="#FF9800",
            icon="▲",
        ),
        "high": RiskLevel(
            label="high",
            score=75.0,
            description="Risco Alto - Ação recomendada",
            color="#FF5722",
            icon="◆",
        ),
        "very_high": RiskLevel(
            label="very_high",
            score=100.0,
            description="Risco Muito Alto - Ação urgente necessária",
            color="#B71C1C",
            icon="■",
        ),
    }

    def __init__(self, db_session: AsyncSession):
        self.db = db_session

    async def classify_measurement(
        self, measurement_id: int, force_reclassify: bool = False
    ) -> Optional[ClassificationResponse]:
        """
        Classifica uma medição individual baseada em regras determinísticas.

        Args:
            measurement_id: ID da medição a classificar
            force_reclassify: Se True, reclassifica mesmo se já houver classificação

        Returns:
            ClassificationResponse ou None se não for aplicável
        """
        # Buscar a medição
        result = await self.db.execute(
            select(Measurement)
            .options(
                # Eager loading para evitar queries adicionais
                # selectinload seria melhor, mas simplificando
            )
            .filter(Measurement.id == measurement_id)
        )
        measurement = result.scalar_one_or_none()

        if not measurement:
            logger.warning(f"Measurement {measurement_id} not found")
            return None

        # Verificar se já existe classificação
        if not force_reclassify:
            existing = await self.db.execute(
                select(Classification).filter(Classification.measurement_id == measurement_id).limit(1)
            )
            if existing.scalar_one_or_none():
                logger.debug(f"Measurement {measurement_id} already classified, skipping")
                return None

        # Buscar o indicador
        result = await self.db.execute(select(Indicator).filter(Indicator.id == measurement.indicator_id))
        indicator = result.scalar_one_or_none()

        if not indicator:
            logger.warning(f"Indicator {measurement.indicator_id} not found")
            return None

        # Aplicar regras de classificação baseadas no indicador
        classification_result = self._apply_classification_rules(
            indicator_code=indicator.code,
            value=measurement.value,
            unit=measurement.unit,
            measurement_type=measurement.measurement_type,
            metadata=measurement.metadata or {},
        )

        if not classification_result:
            logger.debug(f"No classification rules for indicator {indicator.code}")
            return None

        # Criar a classificação no banco
        new_classification = Classification(
            measurement_id=measurement_id,
            classification_type=classification_result["type"],
            label=classification_result["label"],
            score=classification_result["score"],
            rule_version=self.RULE_VERSION,
            metadata=classification_result.get("metadata", {}),
        )

        self.db.add(new_classification)
        await self.db.commit()
        await self.db.refresh(new_classification)

        logger.info(
            f"Classified measurement {measurement_id} as {classification_result['label']} "
            f"(score: {classification_result['score']})"
        )

        return ClassificationResponse.model_validate(new_classification)

    def _apply_classification_rules(
        self,
        indicator_code: str,
        value: float,
        unit: str,
        measurement_type: str,
        metadata: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        """
        Aplica regras de classificação determinísticas.

        IMPORTANTE: Os thresholds aqui são PLACEHOLDER.
        No futuro, serão configuráveis via API/banco de dados.

        Args:
            indicator_code: Código do indicador (ex: 'precipitation', 'rain_24h_obs')
            value: Valor medido
            unit: Unidade de medida
            measurement_type: Tipo de medição (observed, forecast, current)
            metadata: Metadados adicionais

        Returns:
            Dict com 'type', 'label', 'score' e 'metadata' ou None
        """
        # Regras para precipitação (chuva)
        if indicator_code in ["precipitation", "rain_24h_obs"]:
            return self._classify_rainfall(value, unit, measurement_type)

        # Regras para temperatura
        elif indicator_code == "temp_2m":
            return self._classify_temperature(value, unit)

        # Regras para umidade
        elif indicator_code == "humidity":
            return self._classify_humidity(value, unit)

        # Sem regras definidas para este indicador
        return None

    def _classify_rainfall(self, value: float, unit: str, measurement_type: str) -> Dict[str, Any]:
        """
        Classificação indicativa de precipitação.

        ATENÇÃO: Thresholds NÃO VALIDADOS - Critérios em fase experimental.
        Valores de referência genéricos (mm/24h):
        - < 10mm: Leve
        - 10-25mm: Moderada
        - 25-50mm: Forte
        - > 50mm: Muito forte

        NÃO representa classificação oficial de risco de alagamento.
        Requer validação técnica e calibração local.
        """
        classification_type = "precipitation_level"

        # Thresholds PLACEHOLDER - NÃO VALIDADOS
        if value < 10:
            label = "low"
            score = 20.0
        elif value < 25:
            label = "moderate"
            score = 50.0
        elif value < 50:
            label = "high"
            score = 75.0
        else:
            label = "very_high"
            score = 95.0

        return {
            "type": classification_type,
            "label": label,
            "score": score,
            "metadata": {
                "threshold_version": "placeholder-v1",
                "rule_source": self.RULE_SOURCE,
                "validated": self.VALIDATED,
                "measurement_type": measurement_type,
                "value": value,
                "unit": unit,
                "warning": "Critérios experimentais - não validados tecnicamente",
            },
        }

    def _classify_temperature(self, value: float, unit: str) -> Dict[str, Any]:
        """
        Classificação indicativa de temperatura.

        ATENÇÃO: Thresholds NÃO VALIDADOS - Critérios experimentais.
        Requer validação técnica e calibração local.
        """
        classification_type = "temperature_level"

        # Thresholds PLACEHOLDER - NÃO VALIDADOS
        if value < 15 or value > 35:
            label = "high"
            score = 80.0
        elif value < 18 or value > 32:
            label = "moderate"
            score = 50.0
        else:
            label = "low"
            score = 20.0

        return {
            "type": classification_type,
            "label": label,
            "score": score,
            "metadata": {
                "threshold_version": "placeholder-v1",
                "rule_source": self.RULE_SOURCE,
                "validated": self.VALIDATED,
                "value": value,
                "unit": unit,
                "warning": "Critérios experimentais - não validados tecnicamente",
            },
        }

    def _classify_humidity(self, value: float, unit: str) -> Dict[str, Any]:
        """
        Classificação indicativa de umidade.

        ATENÇÃO: Thresholds NÃO VALIDADOS - Critérios experimentais.
        Requer validação técnica e calibração local.
        """
        classification_type = "humidity_level"

        # Thresholds PLACEHOLDER - NÃO VALIDADOS
        if value < 30 or value > 90:
            label = "high"
            score = 75.0
        elif value < 40 or value > 80:
            label = "moderate"
            score = 50.0
        else:
            label = "low"
            score = 25.0

        return {
            "type": classification_type,
            "label": label,
            "score": score,
            "metadata": {
                "threshold_version": "placeholder-v1",
                "rule_source": self.RULE_SOURCE,
                "validated": self.VALIDATED,
                "value": value,
                "unit": unit,
                "warning": "Critérios experimentais - não validados tecnicamente",
            },
        }

    async def get_classification(self, classification_id: int) -> Optional[ClassificationResponse]:
        """Busca uma classificação por ID."""
        result = await self.db.execute(select(Classification).filter(Classification.id == classification_id))
        classification = result.scalar_one_or_none()

        if not classification:
            return None

        return ClassificationResponse.model_validate(classification)

    async def get_classifications_for_measurement(self, measurement_id: int) -> List[ClassificationResponse]:
        """Retorna todas as classificações de uma medição."""
        result = await self.db.execute(
            select(Classification)
            .filter(Classification.measurement_id == measurement_id)
            .order_by(desc(Classification.classified_at))
        )
        classifications = result.scalars().all()

        return [ClassificationResponse.model_validate(c) for c in classifications]

    async def assess_current_risk(
        self, territory_code: Optional[str] = None, indicator_codes: Optional[List[str]] = None
    ) -> RiskAssessment:
        """
        Avalia o risco atual consolidado baseado nas classificações mais recentes.

        Args:
            territory_code: Código do território (opcional, filtra por território)
            indicator_codes: Lista de indicadores a considerar (opcional)

        Returns:
            RiskAssessment com avaliação consolidada
        """
        # TODO: Implementar lógica de agregação de múltiplas classificações
        # Por enquanto, retorna estrutura básica
        now = datetime.utcnow()

        # Buscar território se fornecido
        territory_name = None
        if territory_code:
            result = await self.db.execute(select(Territory).filter(Territory.code == territory_code))
            territory = result.scalar_one_or_none()
            if territory:
                territory_name = territory.name

        # Por enquanto, retornando assessment básico
        # TODO: Calcular baseado em classificações reais
        return RiskAssessment(
            territory_code=territory_code,
            territory_name=territory_name,
            assessment_time=now,
            overall_risk=self.RISK_LEVELS["low"],
            indicators=[],
            recommendations=[
                "Monitorar continuamente os indicadores climáticos",
                "Verificar previsões atualizadas",
            ],
            metadata={"note": "Assessment placeholder - implementação completa em desenvolvimento"},
        )

    async def get_risk_statistics(
        self,
        start_date: datetime,
        end_date: datetime,
        classification_type: Optional[str] = None,
        territory_code: Optional[str] = None,
    ) -> RiskStatistics:
        """
        Retorna estatísticas agregadas de classificações de risco em um período.

        Args:
            start_date: Data inicial
            end_date: Data final
            classification_type: Tipo de classificação (opcional)
            territory_code: Código do território (opcional)

        Returns:
            RiskStatistics com estatísticas agregadas
        """
        # Construir query base
        query = select(Classification).filter(
            and_(
                Classification.classified_at >= start_date,
                Classification.classified_at <= end_date,
            )
        )

        if classification_type:
            query = query.filter(Classification.classification_type == classification_type)

        # TODO: Adicionar filtro por território (requer join com Measurement)

        result = await self.db.execute(query)
        classifications = result.scalars().all()

        # Calcular estatísticas
        total = len(classifications)
        if total == 0:
            # Sem dados
            return RiskStatistics(
                period_start=start_date,
                period_end=end_date,
                total_assessments=0,
                risk_distribution={"low": 0, "moderate": 0, "high": 0, "very_high": 0},
                average_score=0.0,
                max_score=0.0,
                min_score=0.0,
                trending_up=False,
            )

        # Distribuição de labels
        distribution = {"low": 0, "moderate": 0, "high": 0, "very_high": 0}
        scores = []

        for c in classifications:
            if c.label in distribution:
                distribution[c.label] += 1
            if c.score is not None:
                scores.append(c.score)

        # Calcular tendência (simplificado - comparar primeira metade vs segunda metade)
        mid_point = start_date + (end_date - start_date) / 2
        first_half_avg = sum(c.score or 0 for c in classifications if c.classified_at < mid_point) / max(
            sum(1 for c in classifications if c.classified_at < mid_point), 1
        )
        second_half_avg = sum(c.score or 0 for c in classifications if c.classified_at >= mid_point) / max(
            sum(1 for c in classifications if c.classified_at >= mid_point), 1
        )

        trending_up = second_half_avg > first_half_avg

        return RiskStatistics(
            period_start=start_date,
            period_end=end_date,
            total_assessments=total,
            risk_distribution=distribution,
            average_score=sum(scores) / len(scores) if scores else 0.0,
            max_score=max(scores) if scores else 0.0,
            min_score=min(scores) if scores else 0.0,
            trending_up=trending_up,
        )

    async def classify_recent_measurements(
        self, hours: int = 24, indicator_codes: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Classifica medições recentes que ainda não foram classificadas.

        Args:
            hours: Número de horas para trás a considerar
            indicator_codes: Lista de indicadores específicos (opcional)

        Returns:
            Dict com estatísticas de classificação
        """
        since = datetime.utcnow() - timedelta(hours=hours)

        # Buscar medições recentes sem classificação
        query = (
            select(Measurement)
            .outerjoin(Classification, Classification.measurement_id == Measurement.id)
            .filter(
                and_(
                    Measurement.reference_time >= since,
                    Classification.id.is_(None),  # Sem classificação
                )
            )
        )

        if indicator_codes:
            # Join com Indicator para filtrar
            query = (
                query.join(Indicator, Measurement.indicator_id == Indicator.id).filter(
                    Indicator.code.in_(indicator_codes)
                )
            )

        result = await self.db.execute(query)
        measurements = result.scalars().all()

        # Classificar cada uma
        classified = 0
        skipped = 0
        errors = 0

        for measurement in measurements:
            try:
                result = await self.classify_measurement(measurement.id)
                if result:
                    classified += 1
                else:
                    skipped += 1
            except Exception as e:
                logger.error(f"Error classifying measurement {measurement.id}: {e}")
                errors += 1

        return {
            "total_found": len(measurements),
            "classified": classified,
            "skipped": skipped,
            "errors": errors,
            "hours_range": hours,
        }
