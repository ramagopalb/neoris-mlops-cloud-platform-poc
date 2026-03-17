import pytest
from observability import (
    Metric, MetricsRegistry, AlertRule, AlertSeverity, AlertState,
    AlertManager, ServiceHealthChecker
)


def test_metrics_registry_record_and_latest():
    reg = MetricsRegistry()
    reg.record("cpu_usage", 45.0, {"node": "node-1"})
    reg.record("cpu_usage", 70.0, {"node": "node-1"})
    val = reg.latest("cpu_usage", {"node": "node-1"})
    assert val == 70.0


def test_metrics_registry_query():
    reg = MetricsRegistry()
    reg.record("mem_usage", 30.0)
    reg.record("mem_usage", 50.0)
    series = reg.query("mem_usage")
    assert len(series) == 2


def test_metrics_registry_missing():
    reg = MetricsRegistry()
    assert reg.latest("nonexistent") is None


def test_metrics_registry_series_count():
    reg = MetricsRegistry()
    reg.record("cpu", 10.0)
    reg.record("cpu", 20.0)
    reg.record("mem", 30.0)
    assert reg.series_count() == 3


def test_alert_rule_fires():
    reg = MetricsRegistry()
    reg.record("cpu_usage", 95.0)
    rule = AlertRule(
        name="high-cpu",
        severity=AlertSeverity.CRITICAL,
        condition=lambda r: (r.latest("cpu_usage") or 0) > 90,
    )
    assert rule.evaluate(reg)
    assert rule.state == AlertState.FIRING
    assert rule.fire_count == 1


def test_alert_rule_resolves():
    reg = MetricsRegistry()
    reg.record("cpu_usage", 95.0)
    rule = AlertRule(
        name="high-cpu",
        severity=AlertSeverity.CRITICAL,
        condition=lambda r: (r.latest("cpu_usage") or 0) > 90,
    )
    rule.evaluate(reg)  # fires
    reg.record("cpu_usage", 40.0)
    rule.evaluate(reg)  # resolves
    assert rule.state == AlertState.RESOLVED


def test_alert_manager_evaluate():
    reg = MetricsRegistry()
    reg.record("error_rate", 0.05)
    manager = AlertManager()
    manager.set_registry(reg)
    manager.add_rule(AlertRule(
        name="high-error-rate",
        severity=AlertSeverity.WARNING,
        condition=lambda r: (r.latest("error_rate") or 0) > 0.03,
    ))
    result = manager.evaluate_all()
    assert result["firing_count"] == 1
    assert result["total_rules"] == 1


def test_alert_manager_critical_firing():
    reg = MetricsRegistry()
    reg.record("memory", 98.0)
    manager = AlertManager()
    manager.set_registry(reg)
    manager.add_rule(AlertRule(
        name="oom-risk",
        severity=AlertSeverity.CRITICAL,
        condition=lambda r: (r.latest("memory") or 0) > 95,
    ))
    manager.evaluate_all()
    critical = manager.critical_firing()
    assert len(critical) == 1
    assert critical[0].name == "oom-risk"


def test_service_health_sla_met():
    checker = ServiceHealthChecker("api-service", sla_target_pct=99.9)
    for _ in range(999):
        checker.record_check(True)
    checker.record_check(False)  # 1 failure in 1000 = 99.9%
    assert checker.uptime_pct == 99.9
    assert checker.sla_met


def test_service_health_sla_breached():
    checker = ServiceHealthChecker("ml-service", sla_target_pct=99.9)
    for _ in range(95):
        checker.record_check(True)
    for _ in range(5):
        checker.record_check(False)
    assert not checker.sla_met
    assert checker.error_budget_remaining_pct == 0.0
