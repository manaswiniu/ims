import uuid
from pathlib import Path

import boto3
from botocore.config import Config as BotoConfig
from flask import current_app

URL_LIFETIME = 3600


def storage_enabled():
    return bool(current_app.config["S3_BUCKET"])


def _client():
    return boto3.client(
        "s3",
        region_name=current_app.config["AWS_REGION"],
        config=BotoConfig(signature_version="s3v4", s3={"addressing_style":"virtual"}),
    )


def upload_image(file):
    key = f"products/{uuid.uuid4().hex}{Path(file.filename).suffix.lower()}"
    _client().upload_fileobj(
        file.stream,
        current_app.config["S3_BUCKET"],
        key,
        ExtraArgs={"ContentType": file.mimetype},
    )
    return key


def upload_pdf(key, data):
    _client().put_object(
        Bucket=current_app.config["S3_BUCKET"],
        Key=key,
        Body=data,
        ContentType="application/pdf",
    )


def delete_image(key):
    try:
        _client().delete_object(Bucket=current_app.config["S3_BUCKET"], Key=key)
    except Exception:
        current_app.logger.exception("Could not delete %s from S3", key)


def file_url(key, download_name=None):
    params = {"Bucket": current_app.config["S3_BUCKET"], "Key": key}
    if download_name:
        params["ResponseContentDisposition"] = f'attachment; filename="{download_name}"'
    return _client().generate_presigned_url(
        "get_object", Params=params, ExpiresIn=URL_LIFETIME
    )


def image_url(key):
    if not key or not storage_enabled():
        return None
    return file_url(key)