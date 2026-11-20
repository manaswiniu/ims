from email.message import EmailMessage

import boto3
from flask import current_app


def _ses():
    return boto3.client("ses", region_name=current_app.config["AWS_REGION"])


def send_email(recipients, subject, body):
    sender = current_app.config["SES_SENDER"]
    if not sender or not recipients:
        current_app.logger.info(
            "EMAIL to %s\nSubject: %s\n\n%s", ", ".join(recipients) or "(nobody)", subject, body
        )
        return

    _ses().send_email(
        Source=sender,
        Destination={"ToAddresses": list(recipients)},
        Message={
            "Subject": {"Data": subject},
            "Body": {"Text": {"Data": body}},
        },
    )


def send_invoice_email(order, pdf):
    shop = current_app.config["SHOP_NAME"]
    customer = order.customer
    subject = f"Invoice {order.invoice_number} from {shop}"
    body = (
        f"Hello {customer.name},\n\n"
        f"Your invoice {order.invoice_number} for {order.total:,.2f} is attached.\n\n"
        f"Thank you,\n{shop}"
    )

    sender = current_app.config["SES_SENDER"]
    if not sender:
        current_app.logger.info("INVOICE EMAIL to %s\nSubject: %s\n\n%s", customer.email, subject, body)
        return

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = customer.email
    message.set_content(body)
    message.add_attachment(
        pdf, maintype="application", subtype="pdf", filename=f"{order.invoice_number}.pdf"
    )
    _ses().send_raw_email(
        Source=sender,
        Destinations=[customer.email],
        RawMessage={"Data": message.as_bytes()},
    )


def notify_low_stock(products):
    recipients = current_app.config["LOW_STOCK_ALERT_EMAILS"]
    lines = [
        f"{p.sku}  {p.name}: {p.stock_qty} left (reorder level {p.reorder_level})"
        for p in products
    ]
    body = (
        "These products just reached their reorder level:\n\n"
        + "\n".join(lines)
        + "\n\nDraft purchase orders have been created for any with a preferred supplier."
    )
    count = len(products)
    subject = f"Low stock: {count} product{'s' if count != 1 else ''}"
    send_email(recipients, subject, body)
