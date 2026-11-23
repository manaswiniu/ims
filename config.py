import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    LOW_STOCK_ALERT_EMAILS = [
        email.strip()
        for email in os.environ.get("LOW_STOCK_ALERT_EMAILS", "").split(",")
        if email.strip()
    ]
    SES_SENDER = os.environ.get("SES_SENDER")
    AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
    S3_BUCKET = os.environ.get("S3_BUCKET")
    CLOUDWATCH_LOG_GROUP = os.environ.get("CLOUDWATCH_LOG_GROUP")
    SHOP_NAME = os.environ.get("SHOP_NAME", "IMS Store")
    SHOP_ADDRESS = os.environ.get("SHOP_ADDRESS", "")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test-only-secret-key"
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = os.environ.get("TEST_DATABASE_URL")
    CLOUDWATCH_LOG_GROUP = None
