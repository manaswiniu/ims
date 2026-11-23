import logging

import boto3
import watchtower


def configure_cloudwatch(app):
    group = app.config.get("CLOUDWATCH_LOG_GROUP")
    if not group:
        return None

    try:
        handler = watchtower.CloudWatchLogHandler(
            log_group_name=group,
            log_stream_name="{machine_name}/{process_id}",
            boto3_client=boto3.client("logs", region_name=app.config["AWS_REGION"]),
            create_log_group=True,
        )
    except Exception:
        app.logger.exception("CloudWatch logging could not be started")
        return None

    handler.setFormatter(logging.Formatter("%(levelname)s %(name)s %(message)s"))
    app.logger.addHandler(handler)
    return handler
