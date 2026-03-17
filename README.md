# NEORIS MLOps Cloud Platform POC

Proof-of-concept demonstrating Senior Cloud & DevOps Engineering skills aligned with NEORIS requirements: AWS infrastructure automation with Terraform, CI/CD pipelines for ML model training and deployment, MLOps practices, cost optimisation, and observability.

## Architecture

```
┌──────────────────────────────────────────────────────────┐
│              NEORIS MLOps Cloud Platform                  │
├─────────────┬─────────────┬─────────────┬────────────────┤
│   AWS Infra │  CI/CD      │  MLOps      │  Cost          │
│(EKS/RDS/IAM)│  Pipeline   │  Pipeline   │  Optimiser     │
│  Terraform  │ (Stages/    │ (Training/  │ (Right-sizing/ │
│  Modules    │  Approval)  │  Registry)  │  RI Planning)  │
└──────┬──────┴──────┬──────┴──────┬──────┴──────┬─────────┘
       │             │             │             │
       └─────────────┴──────┬──────┘─────────────┘
                            │
                   ┌────────┴───────────┐
                   │  Observability     │
                   │(Metrics/Alerts/SLA)│
                   └────────────────────┘
```

## Modules

| Module | Description | Key Technologies |
|--------|-------------|--------------------|
| `aws_infrastructure.py` | Terraform-driven AWS resource management: EKS, RDS, IAM policies, environment provisioning | Terraform, AWS |
| `cicd_pipeline.py` | Stage-dependent pipeline execution, approval gates, artefact tracking, rollback controller | CI/CD patterns |
| `mlops_pipeline.py` | ML model training job scheduling, artefact versioning, registry, experiment cost tracking | MLOps, Python |
| `cost_optimizer.py` | Resource right-sizing, idle termination, Reserved Instance planning, budget policy enforcement | AWS Cost Explorer |
| `observability.py` | Prometheus-style metrics registry, alert rule evaluation, SLA health checking, error budget | Prometheus, Grafana |

## Quick Start

```bash
pip install -r requirements.txt
pytest -q
```

## Test Coverage

- `tests/test_aws_infrastructure.py` — EKS config, RDS production-readiness, IAM wildcard detection, Terraform HCL rendering, environment provisioning
- `tests/test_cicd_pipeline.py` — stage execution, dependency resolution, approval gates, rollback controller
- `tests/test_mlops_pipeline.py` — training job cost calculation, model promotion, quality gates, experiment tracker
- `tests/test_cost_optimizer.py` — idle detection, right-sizing, savings calculation, budget policy
- `tests/test_observability.py` — metric recording, alert firing/resolution, SLA tracking, error budget
