from io import BytesIO

import boto3
import pytest
from flask import current_app

from app.extensions import db
from app.models import Product
from app.services import storage
from tests.conftest import login


class FakeS3:
    def __init__(self):
        self.uploaded = []
        self.deleted = []

    def upload_fileobj(self, stream, bucket, key, ExtraArgs):
        self.uploaded.append((bucket, key, ExtraArgs["ContentType"]))

    def delete_object(self, Bucket, Key):
        self.deleted.append((Bucket, Key))

    def generate_presigned_url(self, operation, Params, ExpiresIn):
        return f"https://signed.example/{Params['Key']}?expires={ExpiresIn}"


@pytest.fixture
def s3(monkeypatch):
    fake = FakeS3()
    monkeypatch.setitem(current_app.config, "S3_BUCKET", "ims-test-bucket")
    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: fake)
    return fake


def edit_form(product, **extra):
    data = {
        "sku": product.sku,
        "name": product.name,
        "category_id": product.category_id,
        "unit_price": "12.99",
        "cost_price": "5.60",
        "reorder_level": 2,
    }
    data.update(extra)
    return data


def test_image_url_is_empty_without_a_bucket(monkeypatch):
    monkeypatch.setitem(current_app.config, "S3_BUCKET", None)
    assert storage.image_url("products/abc.png") is None


def test_image_url_is_presigned(s3):
    assert storage.image_url("products/abc.png").startswith("https://signed.example/products/abc.png")
    assert storage.image_url(None) is None


def test_admin_can_upload_a_product_image(client, sample, s3):
    login(client, "admin")
    response = client.post(
        f"/products/{sample.tape.id}/edit",
        data=edit_form(sample.tape, image=(BytesIO(b"fake image"), "tape.png")),
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
    assert len(s3.uploaded) == 1
    bucket, key, content_type = s3.uploaded[0]
    assert bucket == "ims-test-bucket"
    assert key.startswith("products/") and key.endswith(".png")
    assert content_type == "image/png"

    db.session.expire_all()
    assert db.session.get(Product, sample.tape.id).image_key == key


def test_replacing_an_image_deletes_the_old_one(client, sample, s3):
    sample.tape.image_key = "products/old.png"
    db.session.commit()

    login(client, "admin")
    client.post(
        f"/products/{sample.tape.id}/edit",
        data=edit_form(sample.tape, image=(BytesIO(b"fake image"), "new.jpg")),
        content_type="multipart/form-data",
    )

    assert s3.deleted == [("ims-test-bucket", "products/old.png")]


def test_non_image_files_are_rejected(client, sample, s3):
    login(client, "admin")
    response = client.post(
        f"/products/{sample.tape.id}/edit",
        data=edit_form(sample.tape, image=(BytesIO(b"hello"), "notes.txt")),
        content_type="multipart/form-data",
    )

    assert response.status_code == 200
    assert b"Use a jpg, png or webp image." in response.data
    assert s3.uploaded == []
