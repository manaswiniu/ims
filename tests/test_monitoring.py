import logging

import boto3
import pytest
from flask import current_app

from app.extensions import db
from app.services import monitoring
from app.services.inventory import create_sale
from tests.conftest import login


class FakeHandler(logging.Handler):
    instances = []

    def __init__(self, **kwargs):
        super().__init__()
        self.kwargs = kwargs
        self.messages = []
        FakeHandler.instances.append(self)

    def emit(self, record):
        self.messages.append(self.format(record))


@pytest.fixture
def cloudwatch(monkeypatch):
    FakeHandler.instances = []
    monkeypatch.setattr(monitoring.watchtower, "CloudWatchLogHandler", FakeHandler)
    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: object())
    monkeypatch.setitem(current_app.config, "CLOUDWATCH_LOG_GROUP", "/ims/test")
    yield
    for handler in FakeHandler.instances:
        current_app.logger.removeHandler(handler)


def test_logging_stays_off_without_a_log_group():
    assert monitoring.configure_cloudwatch(current_app) is None


def test_log_group_turns_cloudwatch_logging_on(cloudwatch):
    handler = monitoring.configure_cloudwatch(current_app)

    assert handler.kwargs["log_group_name"] == "/ims/test"
    assert handler.kwargs["create_log_group"] is True
    current_app.logger.error("something broke")
    assert handler.messages == ["ERROR app something broke"]


def test_app_still_starts_when_cloudwatch_is_unreachable(cloudwatch, monkeypatch):
    def broken(**kwargs):
        raise RuntimeError("no network")

    monkeypatch.setattr(monitoring.watchtower, "CloudWatchLogHandler", broken)
    assert monitoring.configure_cloudwatch(current_app) is None


def test_sales_are_logged(client, sample, cloudwatch):
    handler = monitoring.configure_cloudwatch(current_app)
    login(client, "staff")
    client.post(
        "/sales/new",
        data={
            "customer_id": sample.customer.id,
            "lines-0-product_id": sample.hammer.id,
            "lines-0-quantity": "1",
            "notes": "",
        },
    )

    assert any("Sale #" in message and "staff" in message for message in handler.messages)


def test_health_check_reports_ok(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_health_check_fails_when_the_database_is_down(client, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("database is down")

    monkeypatch.setattr(db.session, "execute", broken)
    response = client.get("/health")

    assert response.status_code == 503
    assert response.get_json() == {"status": "database unavailable"}
