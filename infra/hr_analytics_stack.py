from aws_cdk import (
    CfnOutput,
    Stack,
    Tags,
    aws_events as events,
    aws_events_targets as targets,
    aws_glue as glue,
    aws_iam as iam,
    aws_kms as kms,
    aws_s3 as s3,
    aws_s3_deployment as s3deploy,
    aws_sns as sns,
)
from constructs import Construct

from constants import bucket_name, ec2_config, glue_job_parameters, load_medallion_raw
from ec2_docker_host import Ec2DockerHost
from glue_job_factory import GlueJobFactory
from glue_jobs import create_silver_catalog_tables, create_silver_glue_jobs, create_silver_workflow


class HrAnalyticsStack(Stack):
    """HR Analytics — medallion lake (Glue Silver) + EC2 Docker (Neo4j + FastAPI)."""

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        medallion = load_medallion_raw()
        prefixes = medallion["prefixes"]
        glue_cfg = medallion["glue"]
        jobs_cfg = medallion["jobs"]
        artifact_version = glue_cfg.get("artifact_version", "latest")
        lake_bucket_name = bucket_name(self.account, medallion)

        # Import existing bucket if Phase 1 already provisioned it (avoids replacement).
        bucket = s3.Bucket.from_bucket_name(self, "DataLakeBucket", lake_bucket_name)

        # Construct ID must stay "HrPocDataGeneratorRole" to match the already-deployed
        # logical ID. Renaming it while keeping the explicit role_name makes CloudFormation
        # try to create a second role with the same physical name -> deploy collision.
        data_generator_role = iam.Role(
            self,
            "HrPocDataGeneratorRole",
            role_name="HrPocDataGeneratorRole",
            assumed_by=iam.AccountPrincipal(self.account),
            description="Read/write Bronze data in the HR analytics data lake",
        )
        iam.Policy(
            self,
            "GeneratorBronzePolicy",
            roles=[data_generator_role],
            statements=[
                iam.PolicyStatement(
                    actions=["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:ListBucket"],
                    resources=[
                        f"arn:aws:s3:::{lake_bucket_name}",
                        f"arn:aws:s3:::{lake_bucket_name}/{prefixes['bronze']}/*",
                    ],
                )
            ],
        )

        silver_glue_role = iam.Role(
            self,
            "HrSilverGlueRole",
            role_name="HrSilverGlueRole",
            assumed_by=iam.ServicePrincipal("glue.amazonaws.com"),
            description="Glue Silver ETL - read Bronze, write Silver",
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("service-role/AWSGlueServiceRole"),
            ],
        )

        bucket_arn = f"arn:aws:s3:::{lake_bucket_name}"
        prefix_read_actions = ["s3:GetObject", "s3:ListBucket"]
        prefix_write_actions = ["s3:PutObject", "s3:DeleteObject", "s3:AbortMultipartUpload"]

        def prefix_objects(prefix: str) -> list[str]:
            clean = prefix.rstrip("/")
            return [f"{bucket_arn}/{clean}/*"]

        silver_glue_role.add_to_policy(
            iam.PolicyStatement(
                actions=prefix_read_actions,
                resources=[bucket_arn],
                conditions={"StringLike": {"s3:prefix": [
                    f"{prefixes['bronze']}/*",
                    f"{prefixes['scripts']}/*",
                    f"{prefixes['wheels']}/*",
                ]}},
            )
        )
        silver_glue_role.add_to_policy(
            iam.PolicyStatement(
                actions=["s3:GetObject"],
                resources=prefix_objects(prefixes["bronze"])
                + prefix_objects(prefixes["scripts"])
                + prefix_objects(prefixes["wheels"]),
            )
        )
        silver_glue_role.add_to_policy(
            iam.PolicyStatement(
                actions=prefix_write_actions + ["s3:GetObject", "s3:ListBucket"],
                resources=[bucket_arn],
                conditions={"StringLike": {"s3:prefix": [
                    f"{prefixes['silver']}/*",
                    f"{prefixes['spark_ui_logs']}/*",
                ]}},
            )
        )
        silver_glue_role.add_to_policy(
            iam.PolicyStatement(
                actions=prefix_write_actions + ["s3:GetObject"],
                resources=prefix_objects(prefixes["silver"]) + prefix_objects(prefixes["spark_ui_logs"]),
            )
        )
        silver_glue_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "logs:CreateLogGroup",
                    "logs:CreateLogStream",
                    "logs:PutLogEvents",
                ],
                resources=[f"arn:aws:logs:{self.region}:{self.account}:log-group:/aws-glue/*"],
            )
        )

        glue_database = glue.CfnDatabase(
            self,
            "HrAnalyticsDatabase",
            catalog_id=self.account,
            database_input=glue.CfnDatabase.DatabaseInputProperty(
                name=glue_cfg["database_name"],
                description="HR Analytics medallion catalog",
            ),
        )

        silver_glue_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "glue:GetDatabase",
                    "glue:GetDatabases",
                    "glue:GetTable",
                    "glue:GetTables",
                    "glue:GetPartition",
                    "glue:GetPartitions",
                    "glue:CreateTable",
                    "glue:UpdateTable",
                    "glue:CreatePartition",
                    "glue:BatchCreatePartition",
                ],
                resources=[
                    f"arn:aws:glue:{self.region}:{self.account}:catalog",
                    f"arn:aws:glue:{self.region}:{self.account}:database/{glue_cfg['database_name']}",
                    f"arn:aws:glue:{self.region}:{self.account}:table/{glue_cfg['database_name']}/*",
                ],
            )
        )

        scripts_dest = f"{prefixes['scripts']}/{artifact_version}/"
        wheels_dest = f"{prefixes['wheels']}/{artifact_version}/"

        s3deploy.BucketDeployment(
            self,
            "DeployGlueScripts",
            sources=[
                s3deploy.Source.asset(
                    "../phase2/jobs",
                    exclude=["run_local.py", "__main__.py", "__pycache__", "_glue_step.py"],
                )
            ],
            destination_bucket=bucket,
            destination_key_prefix=scripts_dest,
            prune=False,
        )
        s3deploy.BucketDeployment(
            self,
            "DeployGlueWheel",
            sources=[s3deploy.Source.asset("../dist")],
            destination_bucket=bucket,
            destination_key_prefix=wheels_dest,
            prune=False,
        )
        s3deploy.BucketDeployment(
            self,
            "DeploySilverConfig",
            sources=[s3deploy.Source.asset("../phase2/config")],
            destination_bucket=bucket,
            destination_key_prefix="config/phase2/",
            prune=False,
        )

        spark_ui_path = f"s3://{lake_bucket_name}/{prefixes['spark_ui_logs']}/"
        job_params = glue_job_parameters(scale="full")
        job_params["--data_lake_bucket"] = lake_bucket_name

        # Encrypt Glue-written S3 output and CloudWatch logs at rest (SSE-S3, no KMS key
        # to manage). Job bookmarks are disabled, so their encryption is left off.
        security_config = glue.CfnSecurityConfiguration(
            self,
            "SilverSecurityConfig",
            name="hr-silver-security-config",
            encryption_configuration=glue.CfnSecurityConfiguration.EncryptionConfigurationProperty(
                s3_encryptions=[
                    glue.CfnSecurityConfiguration.S3EncryptionProperty(s3_encryption_mode="SSE-S3")
                ],
                cloud_watch_encryption=glue.CfnSecurityConfiguration.CloudWatchEncryptionProperty(
                    cloud_watch_encryption_mode="DISABLED"
                ),
                job_bookmarks_encryption=glue.CfnSecurityConfiguration.JobBookmarksEncryptionProperty(
                    job_bookmarks_encryption_mode="DISABLED"
                ),
            ),
        )

        job_factory = GlueJobFactory(
            self,
            role_arn=silver_glue_role.role_arn,
            bucket_name=lake_bucket_name,
            scripts_prefix=prefixes["scripts"],
            wheels_prefix=prefixes["wheels"],
            spark_ui_logs_path=spark_ui_path,
            artifact_version=artifact_version,
            glue_version=glue_cfg["version"],
            defaults=glue_cfg["defaults"],
            job_parameters=job_params,
            region=self.region,
            security_configuration_name=security_config.name,
        )
        silver_jobs = create_silver_glue_jobs(
            job_factory, jobs_cfg, artifact_version, prefixes["scripts"]
        )
        for job in silver_jobs.values():
            job.add_dependency(glue_database)

        catalog_tables = create_silver_catalog_tables(
            self,
            self.account,
            glue_cfg["database_name"],
            lake_bucket_name,
            prefixes["silver"],
            scale="full",
        )
        for table in catalog_tables:
            table.add_dependency(glue_database)

        create_silver_workflow(self, glue_cfg["workflow_name"], silver_jobs)

        alerts_topic = sns.Topic(
            self,
            "PipelineAlerts",
            topic_name="hr-analytics-pipeline-alerts",
            display_name="HR Analytics Pipeline Alerts",
            master_key=kms.Alias.from_alias_name(self, "SnsManagedKey", "alias/aws/sns"),
        )

        events.Rule(
            self,
            "GlueJobFailureRule",
            description="Alert when any Glue job fails",
            event_pattern=events.EventPattern(
                source=["aws.glue"],
                detail_type=["Glue Job State Change"],
                detail={
                    "state": ["FAILED", "TIMEOUT", "STOPPED"],
                    "jobName": [job.name for job in silver_jobs.values()],
                },
            ),
            targets=[targets.SnsTopic(alerts_topic)],
        )

        if ec2_config(medallion).get("enabled", True):
            Ec2DockerHost(
                self,
                "Ec2DockerHost",
                lake_bucket=bucket,
                lake_bucket_name=lake_bucket_name,
                gold_import_prefix=prefixes["gold_import"],
                medallion=medallion,
            )

        Tags.of(self).add("Project", "hr-analytics")
        Tags.of(self).add("ManagedBy", "cdk")

        CfnOutput(self, "DataLakeBucketName", value=lake_bucket_name)
        CfnOutput(self, "DataGeneratorRoleArn", value=data_generator_role.role_arn)
        CfnOutput(self, "SilverGlueRoleArn", value=silver_glue_role.role_arn)
        CfnOutput(self, "SilverPrefix", value=prefixes["silver"])
        CfnOutput(self, "GlueDatabaseName", value=glue_cfg["database_name"])
        CfnOutput(self, "SilverWorkflowName", value=glue_cfg["workflow_name"])
        CfnOutput(self, "PipelineAlertsTopicArn", value=alerts_topic.topic_arn)
        CfnOutput(self, "GlueScriptsPrefix", value=scripts_dest)
        CfnOutput(self, "GlueWheelsPrefix", value=wheels_dest)
