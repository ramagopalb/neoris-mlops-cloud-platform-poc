import pytest
from cost_optimizer import (
    ResourceUsage, CostAnalyser, RecommendationType,
    CostRecommendation, ReservedInstancePlan, BudgetPolicy
)


def _resource(rid, instance_type, cpu, mem, monthly_cost):
    return ResourceUsage(
        resource_id=rid,
        resource_type="ec2",
        instance_type=instance_type,
        avg_cpu_pct=cpu,
        avg_mem_pct=mem,
        monthly_cost_usd=monthly_cost,
        region="eu-west-2",
    )


def test_resource_is_idle():
    r = _resource("i-001", "m5.xlarge", cpu=2.0, mem=5.0, monthly_cost=168.0)
    assert r.is_idle


def test_resource_is_underutilised():
    r = _resource("i-002", "m5.4xlarge", cpu=15.0, mem=20.0, monthly_cost=672.0)
    assert r.is_underutilised
    assert not r.is_idle


def test_cost_analyser_idle_termination():
    analyser = CostAnalyser()
    analyser.add_resource(_resource("i-idle", "m5.xlarge", cpu=3.0, mem=4.0, monthly_cost=168.0))
    recs = analyser.analyse()
    assert len(recs) == 1
    assert recs[0].recommendation_type == RecommendationType.IDLE_TERMINATION
    assert recs[0].recommended_monthly_usd == 0.0


def test_cost_analyser_right_size():
    analyser = CostAnalyser()
    analyser.add_resource(_resource("i-over", "m5.4xlarge", cpu=10.0, mem=15.0, monthly_cost=672.0))
    recs = analyser.analyse()
    assert any(r.recommendation_type == RecommendationType.RIGHT_SIZE for r in recs)


def test_cost_analyser_potential_savings():
    analyser = CostAnalyser()
    analyser.add_resource(_resource("i-over", "m5.4xlarge", cpu=12.0, mem=18.0, monthly_cost=672.0))
    analyser.analyse()
    savings = analyser.potential_savings()
    assert savings > 0


def test_cost_recommendation_savings_pct():
    rec = CostRecommendation(
        resource_id="i-001",
        recommendation_type=RecommendationType.RIGHT_SIZE,
        current_monthly_usd=672.0,
        recommended_monthly_usd=336.0,
        action="Downsize m5.4xlarge → m5.2xlarge",
    )
    assert abs(rec.savings_pct - 50.0) < 1.0


def test_reserved_instance_plan():
    plan = ReservedInstancePlan("m5.xlarge", "eu-west-2", count=5, term_years=1)
    savings = plan.estimated_savings_pct()
    assert savings > 0.30


def test_budget_policy_ok():
    policy = BudgetPolicy("staging", monthly_limit_usd=1000.0)
    result = policy.check(600.0)
    assert result["status"] == "OK"
    assert result["utilisation_pct"] == 60.0


def test_budget_policy_warning():
    policy = BudgetPolicy("staging", monthly_limit_usd=1000.0)
    result = policy.check(850.0)
    assert result["status"] == "WARNING"
    assert policy.alert_count == 1


def test_budget_policy_breach():
    policy = BudgetPolicy("production", monthly_limit_usd=5000.0)
    result = policy.check(5500.0)
    assert result["status"] == "BREACH"
    assert policy.alert_count == 1
