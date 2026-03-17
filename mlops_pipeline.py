"""
MLOps Pipeline Module

Demonstrates ML model training job scheduling, artefact versioning,
deployment promotion across environments, and per-experiment cost tracking.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional
import time


class ModelStatus(Enum):
    TRAINING = "training"
    TRAINED = "trained"
    STAGING = "staging"
    PRODUCTION = "production"
    DEPRECATED = "deprecated"
    FAILED = "failed"


@dataclass
class TrainingJob:
    job_id: str
    model_name: str
    framework: str  # "pytorch", "tensorflow", "sklearn", "xgboost"
    instance_type: str
    dataset_s3_path: str
    hyperparameters: Dict = field(default_factory=dict)
    gpu_count: int = 0
    duration_seconds: Optional[float] = None
    cost_usd: Optional[float] = None

    # GPU instance cost per hour (simplified)
    _INSTANCE_COSTS = {
        "ml.p3.2xlarge": 3.825,
        "ml.p3.8xlarge": 15.30,
        "ml.m5.xlarge": 0.23,
        "ml.m5.4xlarge": 0.922,
    }

    def calculate_cost(self) -> float:
        if self.duration_seconds is None:
            return 0.0
        hourly = self._INSTANCE_COSTS.get(self.instance_type, 0.50)
        cost = (self.duration_seconds / 3600) * hourly
        self.cost_usd = round(cost, 4)
        return self.cost_usd

    @property
    def uses_gpu(self) -> bool:
        return self.gpu_count > 0


@dataclass
class ModelArtefact:
    model_name: str
    version: str
    s3_uri: str
    framework: str
    metrics: Dict = field(default_factory=dict)  # e.g., {"accuracy": 0.95, "f1": 0.93}
    status: ModelStatus = ModelStatus.TRAINED
    training_job_id: Optional[str] = None

    def promote(self, target_status: ModelStatus) -> bool:
        valid_promotions = {
            ModelStatus.TRAINED: [ModelStatus.STAGING],
            ModelStatus.STAGING: [ModelStatus.PRODUCTION],
            ModelStatus.PRODUCTION: [ModelStatus.DEPRECATED],
        }
        allowed = valid_promotions.get(self.status, [])
        if target_status in allowed:
            self.status = target_status
            return True
        return False

    def meets_quality_gate(self, min_accuracy: float = 0.85) -> bool:
        return self.metrics.get("accuracy", 0.0) >= min_accuracy


class ModelRegistry:
    """Tracks model versions, promotions, and rollbacks per model name."""

    def __init__(self):
        self._models: Dict[str, List[ModelArtefact]] = {}

    def register(self, artefact: ModelArtefact) -> None:
        if artefact.model_name not in self._models:
            self._models[artefact.model_name] = []
        self._models[artefact.model_name].append(artefact)

    def get_production_model(self, model_name: str) -> Optional[ModelArtefact]:
        versions = self._models.get(model_name, [])
        prod = [m for m in versions if m.status == ModelStatus.PRODUCTION]
        return prod[-1] if prod else None

    def get_latest(self, model_name: str) -> Optional[ModelArtefact]:
        versions = self._models.get(model_name, [])
        return versions[-1] if versions else None

    def list_versions(self, model_name: str) -> List[str]:
        return [m.version for m in self._models.get(model_name, [])]

    def rollback_production(self, model_name: str) -> Optional[ModelArtefact]:
        versions = self._models.get(model_name, [])
        prod_versions = [m for m in versions if m.status == ModelStatus.PRODUCTION]
        if len(prod_versions) >= 2:
            prod_versions[-1].status = ModelStatus.DEPRECATED
            return prod_versions[-2]
        return None

    def total_models(self) -> int:
        return sum(len(v) for v in self._models.values())


class ExperimentTracker:
    """Tracks ML experiments: training jobs, costs, and metric comparisons."""

    def __init__(self, experiment_name: str):
        self.experiment_name = experiment_name
        self._runs: List[Dict] = []

    def log_run(self, job: TrainingJob, metrics: Dict) -> str:
        run_id = f"run_{len(self._runs) + 1:04d}"
        cost = job.calculate_cost()
        self._runs.append({
            "run_id": run_id,
            "job_id": job.job_id,
            "model_name": job.model_name,
            "framework": job.framework,
            "instance_type": job.instance_type,
            "duration_s": job.duration_seconds,
            "cost_usd": cost,
            "metrics": metrics,
            "hyperparameters": job.hyperparameters,
        })
        return run_id

    def best_run(self, metric: str = "accuracy") -> Optional[Dict]:
        if not self._runs:
            return None
        valid = [r for r in self._runs if metric in r.get("metrics", {})]
        if not valid:
            return None
        return max(valid, key=lambda r: r["metrics"][metric])

    def total_cost(self) -> float:
        return round(sum(r.get("cost_usd", 0.0) for r in self._runs), 4)

    def run_count(self) -> int:
        return len(self._runs)

    def cost_summary(self) -> Dict:
        if not self._runs:
            return {"total_usd": 0.0, "avg_usd": 0.0, "runs": 0}
        costs = [r.get("cost_usd", 0.0) for r in self._runs]
        return {
            "total_usd": round(sum(costs), 4),
            "avg_usd": round(sum(costs) / len(costs), 4),
            "runs": len(costs),
        }
