import pytest
from aws_infrastructure import (
    AwsEksConfig, AwsRdsConfig, IamPolicy, TerraformModule,
    EnvironmentProvisioner
)


def test_eks_config_to_terraform_vars():
    cfg = AwsEksConfig("ml-cluster", "eu-west-2")
    vars_ = cfg.to_terraform_vars()
    assert vars_["cluster_name"] == "ml-cluster"
    assert vars_["region"] == "eu-west-2"
    assert vars_["kubernetes_version"] == "1.28"


def test_eks_autoscaling_valid():
    cfg = AwsEksConfig("ml-cluster", "eu-west-2", min_nodes=2, max_nodes=10, desired_nodes=4)
    assert cfg.is_autoscaling_valid


def test_eks_autoscaling_invalid():
    cfg = AwsEksConfig("ml-cluster", "eu-west-2", min_nodes=5, max_nodes=10, desired_nodes=3)
    assert not cfg.is_autoscaling_valid


def test_rds_production_ready():
    cfg = AwsRdsConfig("mldb", "aurora-postgresql", multi_az=True, backup_retention_days=7)
    assert cfg.is_production_ready


def test_rds_not_production_ready():
    cfg = AwsRdsConfig("dev-db", "mysql", multi_az=False, backup_retention_days=1)
    assert not cfg.is_production_ready


def test_iam_policy_wildcard_detection():
    policy = IamPolicy("admin-policy")
    policy.add_statement("Allow", ["s3:*"], ["*"])
    assert policy.has_wildcard_resource()


def test_iam_policy_no_wildcard():
    policy = IamPolicy("read-policy")
    policy.add_statement("Allow", ["s3:GetObject"], ["arn:aws:s3:::my-bucket/*"])
    assert not policy.has_wildcard_resource()


def test_iam_policy_checksum_stable():
    policy = IamPolicy("stable-policy")
    policy.add_statement("Allow", ["ec2:Describe*"], ["*"])
    c1 = policy.checksum()
    c2 = policy.checksum()
    assert c1 == c2
    assert len(c1) == 16


def test_terraform_module_render_hcl():
    mod = TerraformModule("eks", "terraform-aws-modules/eks/aws")
    mod.add_variable("cluster_name", "my-cluster")
    mod.add_variable("node_count", 3, var_type="number")
    hcl = mod.render_hcl()
    assert 'module "eks"' in hcl
    assert '"my-cluster"' in hcl
    assert "3" in hcl


def test_environment_provisioner():
    prov = EnvironmentProvisioner("staging", "eu-west-2")
    eks = AwsEksConfig("staging-eks", "eu-west-2")
    rds = AwsRdsConfig("staging-rds", "postgres")
    policy = IamPolicy("staging-policy")
    policy.add_statement("Allow", ["s3:GetObject"], ["arn:aws:s3:::data-bucket/*"])
    prov.add_eks_cluster(eks)
    prov.add_rds_instance(rds)
    prov.add_iam_policy(policy)
    result = prov.provision()
    assert result["total_provisioned"] == 3
    assert len(result["resources"]) == 3
    provisioned = prov.list_provisioned()
    assert any("eks:" in p for p in provisioned)
    assert any("rds:" in p for p in provisioned)
