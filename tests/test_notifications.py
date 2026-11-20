import boto3
from flask import current_app

from app.services.notifications import send_email


class FakeSES:
    def __init__(self):
        self.calls = []

    def send_email(self, **kwargs):
        self.calls.append(kwargs)


def test_send_email_uses_ses_when_sender_set(monkeypatch):
    ses = FakeSES()
    monkeypatch.setitem(current_app.config, "SES_SENDER", "alerts@example.com")
    monkeypatch.setattr(boto3, "client", lambda service, region_name: ses)

    send_email(["boss@example.com"], "Low stock: 1 product", "Hammer is low")

    assert len(ses.calls) == 1
    call = ses.calls[0]
    assert call["Source"] == "alerts@example.com"
    assert call["Destination"] == {"ToAddresses": ["boss@example.com"]}
    assert call["Message"]["Subject"]["Data"] == "Low stock: 1 product"


def test_send_email_only_logs_without_sender(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("SES should not be called")

    monkeypatch.setitem(current_app.config, "SES_SENDER", None)
    monkeypatch.setattr(boto3, "client", fail)

    send_email(["boss@example.com"], "Low stock: 1 product", "Hammer is low")
