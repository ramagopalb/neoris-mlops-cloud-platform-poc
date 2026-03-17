"""
Observability Module

Demonstrates monitoring, logging, and alerting for cloud infrastructure and
ML workloads: metric collection, alert rule evaluation, log aggregation, and
SLA-aligned health checks.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Dict, List, Optional
import time


class AlertSeverity(Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AlertState(Enum):
    OK = "ok"
    FIRING = "firing"
    RESOLVED = "resolved"


@dataclass
class Metric:
    name: str
    value: float
    labels: Dict[str, str] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

    def label_string(self) -> str:
        if not self.labels:
            return ""
        parts = [f'{k}="{v}"' for k, v in sorted(self.labels.items())]
        return "{" + ", ".join(parts) + "}"


class MetricsRegistry:
    """In-memory Prometheus-style metric registry."""

    def __init__(self):
        self._metrics: Dict[str, List[Metric]] = {}

    def record(self, name: str, value: float, labels: Optional[Dict[str, str]] = None) -> None:
        m = Metric(name=name, value=value, labels=labels or {})
        if name not in self._metrics:
            self._metrics[name] = []
        self._metrics[name].append(m)

    def latest(self, name: str, labels: Optional[Dict[str, str]] = None) -> Optional[float]:
        series = self._metrics.get(name, [])
        if labels:
            series = [m for m in series if m.labels == labels]
        return series[-1].value if series else None

    def query(self, name: str) -> List[Metric]:
        return list(self._metrics.get(name, []))

    def metric_names(self) -> List[str]:
        return list(self._metrics.keys())

    def series_count(self) -> int:
        return sum(len(v) for v in self._metrics.values())


@dataclass
class AlertRule:
    name: str
    severity: AlertSeverity
    condition: Callable[[MetricsRegistry], bool]
    description: str = ""
    state: AlertState = AlertState.OK
    fire_count: int = 0

    def evaluate(self, registry: MetricsRegistry) -> bool:
        try:
            firing = self.condition(registry)
            if firing:
                self.state = AlertState.FIRING
                self.fire_count += 1
            else:
                if self.state == AlertState.FIRING:
                    self.state = AlertState.RESOLVED
                else:
                    self.state = AlertState.OK
            return firing
        except Exception:
            return False


class AlertManager:
    """Evaluates alert rules, deduplicates, and tracks firing/resolved state."""

    def __init__(self):
        self._rules: List[AlertRule] = []
        self._registry: Optional[MetricsRegistry] = None

    def set_registry(self, registry: MetricsRegistry) -> None:
        self._registry = registry

    def add_rule(self, rule: AlertRule) -> None:
        self._rules.append(rule)

    def evaluate_all(self) -> Dict:
        if self._registry is None:
            return {"error": "No registry attached"}
        firing = []
        resolved = []
        for rule in self._rules:
            is_firing = rule.evaluate(self._registry)
            if is_firing:
                firing.append({"name": rule.name, "severity": rule.severity.value})
            elif rule.state == AlertState.RESOLVED:
                resolved.append(rule.name)
        return {
            "firing": firing,
            "resolved": resolved,
            "total_rules": len(self._rules),
            "firing_count": len(firing),
        }

    def firing_rules(self) -> List[AlertRule]:
        return [r for r in self._rules if r.state == AlertState.FIRING]

    def critical_firing(self) -> List[AlertRule]:
        return [r for r in self._rules
                if r.state == AlertState.FIRING and r.severity == AlertSeverity.CRITICAL]


class ServiceHealthChecker:
    """Tracks SLA compliance for services with uptime percentage calculation."""

    def __init__(self, service_name: str, sla_target_pct: float = 99.9):
        self.service_name = service_name
        self.sla_target_pct = sla_target_pct
        self._checks: List[bool] = []  # True = healthy, False = unhealthy

    def record_check(self, healthy: bool) -> None:
        self._checks.append(healthy)

    @property
    def uptime_pct(self) -> float:
        if not self._checks:
            return 100.0
        return round(sum(self._checks) / len(self._checks) * 100, 3)

    @property
    def sla_met(self) -> bool:
        return self.uptime_pct >= self.sla_target_pct

    @property
    def error_budget_remaining_pct(self) -> float:
        """Percentage of error budget remaining (100% = fully intact)."""
        error_budget = 100.0 - self.sla_target_pct
        used = 100.0 - self.uptime_pct
        if error_budget <= 0:
            return 0.0
        remaining = max(0.0, (error_budget - used) / error_budget * 100)
        return round(remaining, 1)

    @property
    def total_checks(self) -> int:
        return len(self._checks)
