"""
Diagnose and send test emails to both shreyashmane649@gmail.com and anosvoldigoadw1@gmail.com
testing both potential verified sender addresses.
"""

import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from dotenv import load_dotenv

load_dotenv()

SMTP_SERVER = "smtp-relay.brevo.com"
SMTP_PORT = 587
SMTP_LOGIN = os.getenv("BREVO_SMTP_LOGIN", "bd4fa0001@smtp-brevo.com")
SMTP_PASSWORD = os.getenv("BREVO_API_KEY", "")

RECIPIENTS = ["shreyashmane649@gmail.com", "anosvoldigoadw1@gmail.com"]
SENDERS_TO_TEST = [
    "anosvoldigoadw1@gmail.com",
    "shreyashmane649@gmail.com",
]


def send_via_smtp(sender: str, recipient: str, subject: str, message_text: str):
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"Smart Classroom <{sender}>"
    msg["To"] = recipient

    part = MIMEText(message_text, "plain", "utf-8")
    msg.attach(part)

    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=15) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(SMTP_LOGIN, SMTP_PASSWORD)
        send_errs = server.sendmail(sender, [recipient], msg.as_string())
        return send_errs


def run():
    print("=" * 60)
    print("TESTING DELIVERY ACROSS ALL SENDER & RECIPIENT COMBINATIONS")
    print("=" * 60)

    for sender in SENDERS_TO_TEST:
        for recipient in RECIPIENTS:
            print(f"\nSending FROM: {sender}  -->  TO: {recipient}")
            try:
                subject = f"Hii, I am Anos (From {sender})"
                body = f"Hii, I am Anos!\n\nThis is a test message.\nSender: {sender}\nRecipient: {recipient}\nTime: {os.path.basename(__file__)}"
                errs = send_via_smtp(sender, recipient, subject, body)
                print(f"  -> SMTP Server Response: ACCEPTED (Errors: {errs})")
            except Exception as e:
                print(f"  -> FAILED: {e}")


if __name__ == "__main__":
    run()
