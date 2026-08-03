#!/usr/bin/env python3
import os

import aws_cdk as cdk

from constants import load_medallion_raw
from hr_analytics_stack import HrAnalyticsStack

medallion = load_medallion_raw()
region = medallion.get("aws_region", "us-west-2")

app = cdk.App()
HrAnalyticsStack(
    app,
    "HrAnalytics",
    env=cdk.Environment(
        account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
        region=region,
    ),
)
app.synth()
