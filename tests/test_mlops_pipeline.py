import pytest
from mlops_pipeline import (
    TrainingJob, ModelArtefact, ModelStatus, ModelRegistry, ExperimentTracker
)


def _make_job(job_id="job-001", duration_s=3600.0):
    return TrainingJob(
        job_id=job_id,
        model_name="churn-predictor",
        framework="xgboost",
        instance_type="ml.m5.xlarge",
        dataset_s3_path="s3://datasets/churn/train.csv",
        duration_seconds=duration_s,
    )


def test_training_job_cost_calculation():
    job = _make_job(duration_s=3600.0)
    cost = job.calculate_cost()
    # ml.m5.xlarge at $0.23/hour × 1 hour = $0.23
    assert abs(cost - 0.23) < 0.01


def test_training_job_no_gpu():
    job = _make_job()
    assert not job.uses_gpu


def test_training_job_gpu():
    job = TrainingJob("job-gpu", "vision-model", "pytorch", "ml.p3.2xlarge",
                      "s3://data/images/", gpu_count=1, duration_seconds=7200.0)
    assert job.uses_gpu
    cost = job.calculate_cost()
    assert cost > 0


def test_model_artefact_promotion():
    m = ModelArtefact("churn-predictor", "v1.0", "s3://models/v1.0", "xgboost",
                      metrics={"accuracy": 0.93})
    assert m.promote(ModelStatus.STAGING)
    assert m.status == ModelStatus.STAGING
    assert m.promote(ModelStatus.PRODUCTION)
    assert m.status == ModelStatus.PRODUCTION


def test_model_artefact_invalid_promotion():
    m = ModelArtefact("churn-predictor", "v1.0", "s3://models/v1.0", "xgboost")
    # Cannot jump from TRAINED to PRODUCTION directly
    assert not m.promote(ModelStatus.PRODUCTION)


def test_model_quality_gate_pass():
    m = ModelArtefact("model", "v1", "s3://m/v1", "sklearn", metrics={"accuracy": 0.92})
    assert m.meets_quality_gate(min_accuracy=0.85)


def test_model_quality_gate_fail():
    m = ModelArtefact("model", "v1", "s3://m/v1", "sklearn", metrics={"accuracy": 0.70})
    assert not m.meets_quality_gate(min_accuracy=0.85)


def test_model_registry_production_model():
    registry = ModelRegistry()
    m1 = ModelArtefact("churn", "v1.0", "s3://m/v1", "xgboost", metrics={"accuracy": 0.90})
    m1.status = ModelStatus.PRODUCTION
    registry.register(m1)
    prod = registry.get_production_model("churn")
    assert prod is not None
    assert prod.version == "v1.0"


def test_model_registry_list_versions():
    registry = ModelRegistry()
    for ver in ["v1.0", "v1.1", "v2.0"]:
        registry.register(ModelArtefact("fraud-detector", ver, f"s3://m/{ver}", "pytorch"))
    versions = registry.list_versions("fraud-detector")
    assert len(versions) == 3
    assert "v2.0" in versions


def test_experiment_tracker_best_run():
    tracker = ExperimentTracker("churn-experiment")
    job1 = _make_job("j1", 1800.0)
    job2 = _make_job("j2", 3600.0)
    tracker.log_run(job1, {"accuracy": 0.88})
    tracker.log_run(job2, {"accuracy": 0.94})
    best = tracker.best_run("accuracy")
    assert best is not None
    assert best["metrics"]["accuracy"] == 0.94


def test_experiment_tracker_cost_summary():
    tracker = ExperimentTracker("cost-test")
    job = _make_job("j1", 3600.0)
    tracker.log_run(job, {"accuracy": 0.90})
    tracker.log_run(job, {"accuracy": 0.91})
    summary = tracker.cost_summary()
    assert summary["runs"] == 2
    assert summary["total_usd"] > 0
