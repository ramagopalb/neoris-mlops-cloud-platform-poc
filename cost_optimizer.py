"""
Cloud Cost Optimisation Module

Demonstrates AWS cost analysis, right-sizing recommendations, Reserved Instance
planning, and budget policy enforcement via Terraform-tagged infrastructure patterns.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from enum import Enum


class RecommendationType(Enum):
    RIGHT_SIZE = "right_size"
    RESERVED_INSTANCE = "reserved_instance"
    IDLE_TERMINATION = "idle_termination"
    STORAGE_LIFECYCLE = "storage_lifecycle"


@dataclass
class ResourceUsage:
    resource_id: str
    resource_type: str  # "ec2", "rds", "eks_node"
    instance_type: str
    avg_cpu_pct: float
    avg_mem_pct: float
    monthly_cost_usd: float
    region: str
    tags: Dict[str, str] = field(default_factory=dict)

    @property
    def is_underutilised(self) -> bool:
        return self.avg_cpu_pct < 20.0 and self.avg_mem_pct < 30.0

    @property
    def is_idle(self) -> bool:
        return self.avg_cpu_pct < 5.0


@dataclass
class CostRecommendation:
    resource_id: str
    recommendation_type: RecommendationType
    current_monthly_usd: float
    recommended_monthly_usd: float
    action: str
    savings_pct: float = 0.0

    def __post_init__(self):
        if self.current_monthly_usd > 0:
            self.savings_pct = round(
                (self.current_monthly_usd - self.recommended_monthly_usd)
                / self.current_monthly_usd * 100, 1
            )


class CostAnalyser:
    """Analyses AWS resource usage and generates cost optimisation recommendations."""

    # Simplified right-sizing map: current -> cheaper alternative
    _DOWNSIZE_MAP = {
        "m5.4xlarge": ("m5.2xlarge", 0.461),
        "m5.2xlarge": ("m5.xlarge", 0.230),
        "m5.xlarge": ("m5.large", 0.115),
        "r5.4xlarge": ("r5.2xlarge", 0.504),
        "r5.2xlarge": ("r5.xlarge", 0.252),
        "p3.8xlarge": ("p3.2xlarge", 3.825),
    }

    def __init__(self):
        self._resources: List[ResourceUsage] = []
        self._recommendations: List[CostRecommendation] = []

    def add_resource(self, resource: ResourceUsage) -> None:
        self._resources.append(resource)

    def analyse(self) -> List[CostRecommendation]:
        self._recommendations = []
        for r in self._resources:
            if r.is_idle:
                self._recommendations.append(CostRecommendation(
                    resource_id=r.resource_id,
                    recommendation_type=RecommendationType.IDLE_TERMINATION,
                    current_monthly_usd=r.monthly_cost_usd,
                    recommended_monthly_usd=0.0,
                    action=f"Terminate idle {r.resource_type} {r.resource_id}",
                ))
            elif r.is_underutilised and r.instance_type in self._DOWNSIZE_MAP:
                new_type, hourly = self._DOWNSIZE_MAP[r.instance_type]
                new_monthly = round(hourly * 730, 2)
                self._recommendations.append(CostRecommendation(
                    resource_id=r.resource_id,
                    recommendation_type=RecommendationType.RIGHT_SIZE,
                    current_monthly_usd=r.monthly_cost_usd,
                    recommended_monthly_usd=new_monthly,
                    action=f"Downsize {r.instance_type} → {new_type}",
                ))
        return self._recommendations

    def total_monthly_spend(self) -> float:
        return round(sum(r.monthly_cost_usd for r in self._resources), 2)

    def potential_savings(self) -> float:
        return round(sum(
            r.current_monthly_usd - r.recommended_monthly_usd
            for r in self._recommendations
            if r.recommended_monthly_usd < r.current_monthly_usd
        ), 2)

    def recommendations_by_type(self, rtype: RecommendationType) -> List[CostRecommendation]:
        return [r for r in self._recommendations if r.recommendation_type == rtype]


@dataclass
class ReservedInstancePlan:
    instance_type: str
    region: str
    count: int
    term_years: int  # 1 or 3
    payment_option: str = "partial_upfront"

    # Simplified savings percentages vs on-demand
    _SAVINGS = {(1, "partial_upfront"): 0.38, (3, "partial_upfront"): 0.54, (3, "all_upfront"): 0.60}

    def estimated_savings_pct(self) -> float:
        return self._SAVINGS.get((self.term_years, self.payment_option), 0.35)


class BudgetPolicy:
    """Enforces cost budgets per environment tag and alerts on overruns."""

    def __init__(self, environment: str, monthly_limit_usd: float):
        self.environment = environment
        self.monthly_limit_usd = monthly_limit_usd
        self._alerts: List[str] = []

    def check(self, actual_spend: float) -> Dict:
        utilisation_pct = round(actual_spend / self.monthly_limit_usd * 100, 1) if self.monthly_limit_usd > 0 else 0.0
        status = "OK"
        if actual_spend > self.monthly_limit_usd:
            status = "BREACH"
            self._alerts.append(f"Budget breach: ${actual_spend:.2f} > ${self.monthly_limit_usd:.2f}")
        elif utilisation_pct > 80:
            status = "WARNING"
            self._alerts.append(f"Budget warning: {utilisation_pct}% utilised")
        return {
            "environment": self.environment,
            "budget_usd": self.monthly_limit_usd,
            "actual_usd": actual_spend,
            "utilisation_pct": utilisation_pct,
            "status": status,
        }

    @property
    def alert_count(self) -> int:
        return len(self._alerts)
