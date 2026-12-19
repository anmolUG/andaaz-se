#!/usr/bin/env python3
import os
import aws_cdk as cdk
from andaaz_stack import AndaazSeStack

app = cdk.App()
AndaazSeStack(
    app,
    "AndaazSeStack",
    env=cdk.Environment(
        account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
        region=os.environ.get("CDK_DEFAULT_REGION", "ap-southeast-2"),
    ),
)
app.synth()
