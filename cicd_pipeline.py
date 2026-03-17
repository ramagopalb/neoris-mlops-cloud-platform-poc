"""
CI/CD Pipeline Engine Module

Demonstrates GitHub Actions-style pipeline orchestration for ML model training
and deployment: stage-dependent execution, approval gates, artefact promotion,
and automated rollback on failure.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Dict, List, Optional


class StageStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    AWAITING_APPROVAL = "awaiting_approval"


@dataclass
class PipelineStage:
    name: str
    run: Callable[[], bool]
    depends_on: List[str] = field(default_factory=list)
    requires_approval: bool = False
    allow_failure: bool = False
    status: StageStatus = StageStatus.PENDING
    output: Optional[str] = None

    def execute(self) -> bool:
        self.status = StageStatus.RUNNING
        try:
            result = self.run()
            self.status = StageStatus.SUCCESS if result else StageStatus.FAILED
            self.output = "success" if result else "failed"
            return result
        except Exception as exc:
            self.status = StageStatus.FAILED
            self.output = str(exc)
            return False


@dataclass
class Artefact:
    name: str
    version: str
    s3_path: str
    stage_produced_by: str
    metadata: Dict = field(default_factory=dict)


class Pipeline:
    """Executes stages with dependency resolution and artefact tracking."""

    def __init__(self, name: str, environment: str):
        self.name = name
        self.environment = environment
        self._stages: Dict[str, PipelineStage] = {}
        self._artefacts: List[Artefact] = []
        self._approval_granted: Dict[str, bool] = {}

    def add_stage(self, stage: PipelineStage) -> None:
        self._stages[stage.name] = stage

    def grant_approval(self, stage_name: str) -> None:
        self._approval_granted[stage_name] = True

    def register_artefact(self, artefact: Artefact) -> None:
        self._artefacts.append(artefact)

    def _deps_met(self, stage: PipelineStage) -> bool:
        for dep in stage.depends_on:
            dep_stage = self._stages.get(dep)
            if dep_stage is None or dep_stage.status != StageStatus.SUCCESS:
                return False
        return True

    def run(self) -> Dict:
        passed = 0
        failed = 0
        skipped = 0

        for stage in self._stages.values():
            if not self._deps_met(stage):
                stage.status = StageStatus.SKIPPED
                skipped += 1
                continue

            if stage.requires_approval and not self._approval_granted.get(stage.name, False):
                stage.status = StageStatus.AWAITING_APPROVAL
                skipped += 1
                continue

            success = stage.execute()
            if success:
                passed += 1
            else:
                failed += 1

        total = passed + failed + skipped
        overall = "SUCCESS" if failed == 0 and passed > 0 else ("FAILED" if failed > 0 else "INCOMPLETE")
        return {
            "pipeline": self.name,
            "environment": self.environment,
            "overall": overall,
            "stages_passed": passed,
            "stages_failed": failed,
            "stages_skipped": skipped,
            "total_stages": total,
            "artefacts": [{"name": a.name, "version": a.version} for a in self._artefacts],
        }

    def failed_stages(self) -> List[str]:
        return [name for name, s in self._stages.items() if s.status == StageStatus.FAILED]

    def stage_statuses(self) -> Dict[str, str]:
        return {name: s.status.value for name, s in self._stages.items()}


class RollbackController:
    """Tracks deployment versions and executes rollback when a stage fails."""

    def __init__(self, service_name: str):
        self.service_name = service_name
        self._versions: List[str] = []
        self._current: Optional[str] = None
        self._rollback_count: int = 0

    def record_deployment(self, version: str) -> None:
        if self._current is not None:
            self._versions.append(self._current)
        self._current = version

    def rollback(self) -> Optional[str]:
        if not self._versions:
            return None
        previous = self._versions.pop()
        self._current = previous
        self._rollback_count += 1
        return previous

    @property
    def current_version(self) -> Optional[str]:
        return self._current

    @property
    def rollback_count(self) -> int:
        return self._rollback_count

    @property
    def version_history(self) -> List[str]:
        return list(self._versions)
