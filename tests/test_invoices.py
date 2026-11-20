import boto3
import pytest
from flask import current_app

from app.extensions import db
from app.models import SalesOrder
from app.services.inventory import create_sale
from app.services.invoices import build_invoice_pdf
from tests.conftest import login


class FakeAWS:
    def __init__(self):
        self.uploaded = []
        self.emails = []

    def put_object(self, Bucket, Key, Body, ContentType):
        self.uploaded.append((Bucket, Key, ContentType))

    def generate_presigned_url(self, operation, Params, ExpiresIn):
        return f"https://signed.example/{Params['Key']}"

    def send_raw_email(self, Source, Destinations, RawMessage):
        self.emails.append((Source, Destinations, RawMessage["Data"]))


@pytest.fixture
def aws(monkeypatch):
    fake = FakeAWS()
    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: fake)
    return fake


@pytest.fixture
def s3_on(monkeypatch):
    monkeypatch.setitem(current_app.config, "S3_BUCKET", "ims-test-bucket")


@pytest.fixture
def sale(sample):
    sample.customer.email = "walkin@example.com"
    db.session.commit()
    return create_sale(sample.customer.id, [(sample.hammer.id, 2)], sample.admin.id)


def test_invoice_pdf_is_generated(sale):
    pdf = build_invoice_pdf(sale)
    assert pdf.startswith(b"%PDF")
    assert sale.invoice_number == f"INV-{sale.id:05d}"


def test_invoice_requires_login(client, sale):
    response = client.get(f"/sales/{sale.id}/invoice")
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_invoice_downloads_as_pdf_without_s3(client, sale, monkeypatch):
    monkeypatch.setitem(current_app.config, "S3_BUCKET", None)
    login(client, "staff")
    response = client.get(f"/sales/{sale.id}/invoice")

    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    assert response.data.startswith(b"%PDF")
    assert sale.invoice_number in response.headers["Content-Disposition"]


def test_invoice_is_stored_in_s3_once(client, sale, aws, s3_on):
    login(client, "staff")
    first = client.get(f"/sales/{sale.id}/invoice")
    second = client.get(f"/sales/{sale.id}/invoice")

    key = f"invoices/{sale.invoice_number}.pdf"
    assert first.status_code == 302
    assert first.headers["Location"] == f"https://signed.example/{key}"
    assert second.headers["Location"] == first.headers["Location"]
    assert aws.uploaded == [("ims-test-bucket", key, "application/pdf")]

    db.session.expire_all()
    assert db.session.get(SalesOrder, sale.id).invoice_key == key


def test_invoice_falls_back_to_download_when_s3_fails(client, sale, s3_on, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("S3 is down")

    monkeypatch.setattr(boto3, "client", broken)
    login(client, "staff")
    response = client.get(f"/sales/{sale.id}/invoice")

    assert response.status_code == 200
    assert response.mimetype == "application/pdf"


def test_invoice_email_is_sent_with_the_pdf(client, sale, aws, monkeypatch):
    monkeypatch.setitem(current_app.config, "SES_SENDER", "shop@example.com")
    login(client, "staff")
    response = client.post(f"/sales/{sale.id}/invoice/email", follow_redirects=True)

    assert b"Invoice sent to walkin@example.com." in response.data
    assert len(aws.emails) == 1
    source, destinations, raw = aws.emails[0]
    assert source == "shop@example.com"
    assert destinations == ["walkin@example.com"]
    assert sale.invoice_number.encode() in raw


def test_invoice_email_needs_a_customer_email(client, sample, aws, monkeypatch):
    monkeypatch.setitem(current_app.config, "SES_SENDER", "shop@example.com")
    order = create_sale(sample.customer.id, [(sample.hammer.id, 1)], sample.admin.id)
    login(client, "staff")
    response = client.post(f"/sales/{order.id}/invoice/email", follow_redirects=True)

    assert b"This customer has no email address." in response.data
    assert aws.emails == []
