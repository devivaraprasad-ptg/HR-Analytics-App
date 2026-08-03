"""EC2 Docker host for Neo4j + Phase 5 FastAPI — same HrAnalytics stack."""

from __future__ import annotations

from typing import Any

from aws_cdk import (
    CfnOutput,
    RemovalPolicy,
    Stack,
    Tags,
    aws_ec2 as ec2,
    aws_iam as iam,
    aws_s3 as s3,
    aws_s3_deployment as s3deploy,
    aws_secretsmanager as secretsmanager,
)
from constructs import Construct

from constants import INFRA_DIR, REPO_ROOT, ec2_config

BOOTSTRAP_PATH = INFRA_DIR / "userdata" / "bootstrap_docker_host.sh"

# Keep the EC2 app sync small and free of local secrets / build artifacts.
_APP_ASSET_EXCLUDE = [
    "**/__pycache__",
    "**/*.pyc",
    "**/.env",
    ".venv",
    ".git",
    "data",
    "dist",
    "infra/cdk.out",
    "cdk.out",
    "phase1",
    "phase2",
    "tests",
    "docs",
    "phase5/web/node_modules",
    "phase5/web/dist",
    "phase5/web/.vite",
    "*.md",
]


class Ec2DockerHost(Construct):
    """Provisions an EC2 instance that runs docker/docker-compose.yml (Neo4j + API)."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        lake_bucket: s3.IBucket,
        lake_bucket_name: str,
        gold_import_prefix: str,
        medallion: dict[str, Any],
    ) -> None:
        super().__init__(scope, construct_id)

        cfg = ec2_config(medallion)
        stack = Stack.of(self)
        api_port = int(cfg["api_port"])
        app_prefix = str(cfg["app_deploy_prefix"]).rstrip("/")
        gold_scale = str(cfg["gold_scale"])
        volume_gb = int(cfg["volume_size_gb"])

        secret = secretsmanager.Secret(
            self,
            "Neo4jPassword",
            secret_name="hr-analytics/neo4j",
            description="Neo4j password for HR Analytics Docker host",
            generate_secret_string=secretsmanager.SecretStringGenerator(
                secret_string_template='{"username":"neo4j"}',
                generate_string_key="password",
                exclude_punctuation=True,
                password_length=32,
            ),
            removal_policy=RemovalPolicy.DESTROY,
        )

        s3deploy.BucketDeployment(
            self,
            "DeployEc2AppSources",
            sources=[
                s3deploy.Source.asset(
                    str(REPO_ROOT),
                    exclude=_APP_ASSET_EXCLUDE,
                )
            ],
            destination_bucket=lake_bucket,
            destination_key_prefix=f"{app_prefix}/",
            prune=False,
            memory_limit=1024,
        )

        vpc_id = str(cfg.get("vpc_id") or "").strip()
        subnet_id = str(cfg.get("subnet_id") or "").strip()
        if vpc_id:
            vpc = ec2.Vpc.from_lookup(self, "Vpc", vpc_id=vpc_id)
        else:
            vpc = ec2.Vpc.from_lookup(self, "DefaultVpc", is_default=True)

        if subnet_id:
            subnet = ec2.Subnet.from_subnet_id(self, "Ec2Subnet", subnet_id)
            vpc_subnets = ec2.SubnetSelection(subnets=[subnet])
        else:
            vpc_subnets = ec2.SubnetSelection(subnet_type=ec2.SubnetType.PUBLIC)

        security_group = ec2.SecurityGroup(
            self,
            "DockerHostSg",
            vpc=vpc,
            description="HR Analytics Neo4j + FastAPI Docker host",
            allow_all_outbound=True,
        )
        security_group.add_ingress_rule(
            peer=ec2.Peer.ipv4(str(cfg["api_ingress_cidr"])),
            connection=ec2.Port.tcp(api_port),
            description="Phase 5 FastAPI",
        )

        role = iam.Role(
            self,
            "DockerHostRole",
            role_name="HrAnalyticsDockerHostRole",
            assumed_by=iam.ServicePrincipal("ec2.amazonaws.com"),
            description="EC2 Docker host — S3 gold/app read, Secrets, Bedrock, SSM",
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("AmazonSSMManagedInstanceCore"),
            ],
        )

        bucket_arn = f"arn:aws:s3:::{lake_bucket_name}"
        role.add_to_policy(
            iam.PolicyStatement(
                actions=["s3:ListBucket"],
                resources=[bucket_arn],
                conditions={
                    "StringLike": {
                        "s3:prefix": [
                            f"{app_prefix}/*",
                            f"{gold_import_prefix}/*",
                            f"{gold_import_prefix}",
                        ]
                    }
                },
            )
        )
        role.add_to_policy(
            iam.PolicyStatement(
                actions=["s3:GetObject"],
                resources=[
                    f"{bucket_arn}/{app_prefix}/*",
                    f"{bucket_arn}/{gold_import_prefix}/*",
                ],
            )
        )
        secret.grant_read(role)
        role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream",
                    "bedrock:Converse",
                    "bedrock:ConverseStream",
                ],
                resources=["*"],
            )
        )

        bootstrap = BOOTSTRAP_PATH.read_text(encoding="utf-8")
        replacements = {
            "__BUCKET__": lake_bucket_name,
            "__APP_PREFIX__": app_prefix,
            "__GOLD_PREFIX__": gold_import_prefix.rstrip("/"),
            "__SECRET_ARN__": secret.secret_arn,
            "__AWS_REGION__": stack.region,
            "__GOLD_SCALE__": gold_scale,
            "__CORS_ORIGINS__": str(cfg["cors_origins"]),
            "__BEDROCK_MODEL_ID__": str(cfg["bedrock_model_id"]),
            "__API_PORT__": str(api_port),
        }
        for token, value in replacements.items():
            bootstrap = bootstrap.replace(token, value)

        user_data = ec2.UserData.for_linux()
        user_data.add_commands(bootstrap)

        machine_image = ec2.MachineImage.latest_amazon_linux2023(
            cpu_type=ec2.AmazonLinuxCpuType.X86_64,
        )

        key_name = str(cfg.get("key_name") or "").strip() or None
        instance_kwargs: dict[str, Any] = {
            "instance_type": ec2.InstanceType(str(cfg["instance_type"])),
            "machine_image": machine_image,
            "vpc": vpc,
            "vpc_subnets": vpc_subnets,
            "security_group": security_group,
            "role": role,
            "user_data": user_data,
            "block_devices": [
                ec2.BlockDevice(
                    device_name="/dev/xvda",
                    volume=ec2.BlockDeviceVolume.ebs(
                        volume_gb,
                        volume_type=ec2.EbsDeviceVolumeType.GP3,
                        encrypted=True,
                    ),
                )
            ],
            "require_imdsv2": True,
        }
        if key_name:
            instance_kwargs["key_name"] = key_name

        instance = ec2.Instance(self, "DockerHost", **instance_kwargs)
        Tags.of(instance).add("Name", "hr-analytics-docker-host")
        Tags.of(instance).add("Role", "neo4j-fastapi")

        self.instance = instance
        self.security_group = security_group
        self.role = role
        self.secret = secret
        self.api_port = api_port

        CfnOutput(
            stack,
            "DockerHostInstanceId",
            value=instance.instance_id,
            description="EC2 instance running Neo4j + FastAPI",
        )
        CfnOutput(
            stack,
            "DockerHostPrivateIp",
            value=instance.instance_private_ip,
        )
        CfnOutput(
            stack,
            "DockerHostPublicIp",
            value=instance.instance_public_ip,
        )
        CfnOutput(
            stack,
            "Phase5ApiUrl",
            value=f"http://{instance.instance_public_ip}:{api_port}",
            description="Phase 5 FastAPI base URL (use after bootstrap finishes)",
        )
        CfnOutput(
            stack,
            "Neo4jSecretArn",
            value=secret.secret_arn,
        )
        CfnOutput(
            stack,
            "DockerHostRoleArn",
            value=role.role_arn,
        )
