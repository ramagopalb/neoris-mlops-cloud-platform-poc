"""
AWS Infrastructure Management Module

Demonstrates Terraform-driven AWS resource management for ML training and deployment
environments: EKS clusters, RDS instances, S3 buckets, IAM policies, VPC networking.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional
import hashlib
import json


@dataclass
class TerraformVariable:
    name: str
    value: object
    var_type: str = "string"
    description: str = ""


@dataclass
class AwsEksConfig:
    cluster_name: str
    region: str
    node_instance_type: str = "m5.xlarge"
    min_nodes: int = 2
    max_nodes: int = 10
    desired_nodes: int = 3
    kubernetes_version: str = "1.28"

    def to_terraform_vars(self) -> Dict[str, object]:
        return {
            "cluster_name": self.cluster_name,
            "region": self.region,
            "node_instance_type": self.node_instance_type,
            "min_size": self.min_nodes,
            "max_size": self.max_nodes,
            "desired_size": self.desired_nodes,
            "kubernetes_version": self.kubernetes_version,
        }

    @property
    def is_autoscaling_valid(self) -> bool:
        return self.min_nodes <= self.desired_nodes <= self.max_nodes


@dataclass
class AwsRdsConfig:
    identifier: str
    engine: str  # "postgres", "mysql", "aurora-postgresql"
    instance_class: str = "db.t3.medium"
    allocated_storage: int = 100
    multi_az: bool = True
    backup_retention_days: int = 7

    def to_terraform_vars(self) -> Dict[str, object]:
        return {
            "identifier": self.identifier,
            "engine": self.engine,
            "instance_class": self.instance_class,
            "allocated_storage": self.allocated_storage,
            "multi_az": self.multi_az,
            "backup_retention_period": self.backup_retention_days,
        }

    @property
    def is_production_ready(self) -> bool:
        return self.multi_az and self.backup_retention_days >= 7


@dataclass
class IamPolicy:
    name: str
    statements: List[Dict] = field(default_factory=list)

    def add_statement(self, effect: str, actions: List[str], resources: List[str]) -> None:
        self.statements.append({
            "Effect": effect,
            "Action": actions,
            "Resource": resources,
        })

    def to_document(self) -> Dict:
        return {
            "Version": "2012-10-17",
            "Statement": self.statements,
        }

    def has_wildcard_resource(self) -> bool:
        return any("*" in stmt.get("Resource", []) for stmt in self.statements)

    def checksum(self) -> str:
        doc = json.dumps(self.to_document(), sort_keys=True)
        return hashlib.sha256(doc.encode()).hexdigest()[:16]


class TerraformModule:
    """Generates HCL variable blocks and tracks module state."""

    def __init__(self, name: str, source: str, version: str = "~> 1.0"):
        self.name = name
        self.source = source
        self.version = version
        self._variables: Dict[str, TerraformVariable] = {}

    def add_variable(self, name: str, value: object, var_type: str = "string") -> None:
        self._variables[name] = TerraformVariable(name=name, value=value, var_type=var_type)

    def render_hcl(self) -> str:
        lines = [f'module "{self.name}" {{']
        lines.append(f'  source  = "{self.source}"')
        lines.append(f'  version = "{self.version}"')
        for var in self._variables.values():
            val = var.value
            if isinstance(val, bool):
                rendered = str(val).lower()
            elif isinstance(val, str):
                rendered = f'"{val}"'
            else:
                rendered = str(val)
            lines.append(f"  {var.name} = {rendered}")
        lines.append("}")
        return "\n".join(lines)

    @property
    def variable_count(self) -> int:
        return len(self._variables)


class EnvironmentProvisioner:
    """Orchestrates multi-resource AWS environment provisioning for ML workloads."""

    def __init__(self, environment: str, region: str):
        self.environment = environment
        self.region = region
        self._resources: List[Dict] = []
        self._provisioned: List[str] = []

    def add_eks_cluster(self, config: AwsEksConfig) -> None:
        self._resources.append({"type": "eks", "config": config})

    def add_rds_instance(self, config: AwsRdsConfig) -> None:
        self._resources.append({"type": "rds", "config": config})

    def add_iam_policy(self, policy: IamPolicy) -> None:
        self._resources.append({"type": "iam_policy", "config": policy})

    def provision(self) -> Dict:
        results = {"environment": self.environment, "region": self.region, "resources": []}
        for resource in self._resources:
            rtype = resource["type"]
            cfg = resource["config"]
            if rtype == "eks":
                self._provisioned.append(f"eks:{cfg.cluster_name}")
                results["resources"].append({
                    "type": "eks",
                    "name": cfg.cluster_name,
                    "status": "provisioned",
                    "vars": cfg.to_terraform_vars(),
                })
            elif rtype == "rds":
                self._provisioned.append(f"rds:{cfg.identifier}")
                results["resources"].append({
                    "type": "rds",
                    "name": cfg.identifier,
                    "status": "provisioned",
                    "production_ready": cfg.is_production_ready,
                })
            elif rtype == "iam_policy":
                self._provisioned.append(f"iam:{cfg.name}")
                results["resources"].append({
                    "type": "iam_policy",
                    "name": cfg.name,
                    "status": "provisioned",
                    "checksum": cfg.checksum(),
                    "wildcard_resource": cfg.has_wildcard_resource(),
                })
        results["total_provisioned"] = len(self._provisioned)
        return results

    def list_provisioned(self) -> List[str]:
        return list(self._provisioned)
