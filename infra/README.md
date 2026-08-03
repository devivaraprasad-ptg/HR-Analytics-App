# Deploy (single stack: S3 lake + Glue Silver + EC2 Neo4j/FastAPI)

## Prerequisites

1. AWS credentials for the target account; region **`us-west-2`**
2. Existing data-lake bucket `hr-poc-bronze-{account}` (imported, not created)
3. CDK CLI (`npm i -g aws-cdk`) and Python 3.10+
4. Glue wheel built into `../dist/` before deploy
5. (Recommended) Gold CSVs already under `s3://{bucket}/gold_import/scale=pilot/` so EC2 bootstrap can load Neo4j

```bash
cd hr_project/HR
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
pip install -e .
pip install -r infra/requirements.txt
pip wheel . -w dist/
```

## Deploy

```bash
cd infra
cdk bootstrap aws://$ACCOUNT/us-west-2
cdk diff HrAnalytics
cdk deploy HrAnalytics
```

Configure EC2 via `config/medallion.yaml` → `ec2:` (instance type, VPC/subnet, API CIDR, gold scale, CORS). Set `ec2.enabled: false` to skip the Docker host.

## Run Silver workflow

```bash
aws glue start-workflow-run --name hr-silver-workflow --region us-west-2
```

## EC2 Docker host (Neo4j + FastAPI)

After deploy, wait ~10–20 minutes for user-data (Docker install, S3 sync, optional Neo4j import, compose up).

```bash
# From stack outputs:
#   Phase5ApiUrl, DockerHostInstanceId, Neo4jSecretArn

aws ssm start-session --target <DockerHostInstanceId> --region us-west-2
curl http://127.0.0.1:8001/api/health
```

Public health check (if `api_ingress_cidr` allows your IP):

```bash
curl http://<DockerHostPublicIp>:8001/api/health
```

Bootstrap log on the instance: `/var/log/hr-analytics-bootstrap.log`

If Gold was uploaded to S3 **after** first boot, SSM in and re-run import + compose (or terminate/replace the instance so user-data runs again after clearing the `/opt/hr-analytics/.neo4j_loaded` marker).

Neo4j ports **7474/7687** are not opened publicly; use SSM port-forwarding if you need Browser/Bolt.

## Teardown

```bash
cdk destroy HrAnalytics
```

Bucket is retained (`imported` / not destroyed by this stack). Neo4j secret is destroyed with the stack.

## Stack outputs

- `DataLakeBucketName` — bronze + silver + glue + EC2 app artifacts
- `SilverGlueRoleArn` — Glue execution role
- `SilverWorkflowName` — `hr-silver-workflow`
- `PipelineAlertsTopicArn` — SNS failure alerts
- `DockerHostInstanceId` / `DockerHostPublicIp` / `Phase5ApiUrl` — Docker host
- `Neo4jSecretArn` — generated Neo4j password
- `DockerHostRoleArn` — instance role (S3 + Bedrock + SSM)
