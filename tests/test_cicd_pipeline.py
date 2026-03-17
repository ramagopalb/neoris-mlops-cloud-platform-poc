import pytest
from cicd_pipeline import (
    Pipeline, PipelineStage, StageStatus, Artefact, RollbackController
)


def _make_stage(name, run_fn, depends_on=None, requires_approval=False, allow_failure=False):
    return PipelineStage(
        name=name, run=run_fn,
        depends_on=depends_on or [],
        requires_approval=requires_approval,
        allow_failure=allow_failure
    )


def test_pipeline_all_stages_pass():
    p = Pipeline("ml-deploy", "staging")
    p.add_stage(_make_stage("test", lambda: True))
    p.add_stage(_make_stage("build", lambda: True, depends_on=["test"]))
    p.add_stage(_make_stage("deploy", lambda: True, depends_on=["build"]))
    result = p.run()
    assert result["overall"] == "SUCCESS"
    assert result["stages_passed"] == 3


def test_pipeline_stage_failure_skips_dependent():
    p = Pipeline("ml-deploy", "staging")
    p.add_stage(_make_stage("test", lambda: False))
    p.add_stage(_make_stage("deploy", lambda: True, depends_on=["test"]))
    result = p.run()
    assert result["stages_failed"] == 1
    assert result["stages_skipped"] == 1


def test_pipeline_allow_failure_continues():
    p = Pipeline("ml-deploy", "staging")
    p.add_stage(_make_stage("lint", lambda: False, allow_failure=True))
    p.add_stage(_make_stage("test", lambda: True))
    result = p.run()
    assert result["stages_passed"] >= 1


def test_pipeline_approval_gate_blocks_without_grant():
    p = Pipeline("prod-deploy", "production")
    p.add_stage(_make_stage("build", lambda: True))
    p.add_stage(_make_stage("deploy-prod", lambda: True, depends_on=["build"], requires_approval=True))
    result = p.run()
    assert result["stages_skipped"] >= 1


def test_pipeline_approval_gate_passes_with_grant():
    p = Pipeline("prod-deploy", "production")
    p.add_stage(_make_stage("build", lambda: True))
    p.add_stage(_make_stage("deploy-prod", lambda: True, depends_on=["build"], requires_approval=True))
    p.grant_approval("deploy-prod")
    result = p.run()
    assert result["overall"] == "SUCCESS"


def test_pipeline_failed_stages_reported():
    p = Pipeline("ml-deploy", "staging")
    p.add_stage(_make_stage("test", lambda: False))
    p.run()
    assert "test" in p.failed_stages()


def test_pipeline_stage_statuses():
    p = Pipeline("ml-deploy", "staging")
    p.add_stage(_make_stage("test", lambda: True))
    p.run()
    statuses = p.stage_statuses()
    assert statuses["test"] == "success"


def test_pipeline_with_artefact():
    p = Pipeline("ml-deploy", "staging")
    p.add_stage(_make_stage("build", lambda: True))
    p.register_artefact(Artefact("model.pkl", "v1.0", "s3://bucket/model.pkl", "build"))
    result = p.run()
    assert len(result["artefacts"]) == 1
    assert result["artefacts"][0]["name"] == "model.pkl"


def test_rollback_controller():
    rc = RollbackController("recommendation-model")
    rc.record_deployment("v1.0")
    rc.record_deployment("v2.0")
    prev = rc.rollback()
    assert prev == "v1.0"
    assert rc.current_version == "v1.0"
    assert rc.rollback_count == 1


def test_rollback_no_history():
    rc = RollbackController("new-model")
    rc.record_deployment("v1.0")
    result = rc.rollback()
    assert result is None
