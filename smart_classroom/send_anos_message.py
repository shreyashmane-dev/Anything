"""
Send custom message to shreyashmane649@gmail.com from Anos.
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from email.email_manager import email_manager


def send_message():
    to_email = "shreyashmane649@gmail.com"
    to_name = "Shreyash Mane"
    subject = "Hii, I am Anos"
    text_content = "Hii, I am Anos!"
    html_content = """
    <div style="font-family: Arial, sans-serif; padding: 25px; background: #f8fafc; border-radius: 10px; color: #1e293b; max-width: 500px; margin: 0 auto; border: 1px solid #e2e8f0;">
        <h2 style="color: #2563eb; margin-bottom: 12px;">Hii, I am Anos!</h2>
        <p style="font-size: 16px; line-height: 1.5; color: #334155;">
            This email was sent directly via your Smart Classroom Attendance Brevo SMTP integration.
        </p>
        <div style="margin-top: 20px; padding: 12px; background: #ffffff; border-radius: 6px; border: 1px solid #cbd5e1;">
            <p style="margin: 0; font-weight: bold; color: #166534;">✓ Brevo SMTP Delivery Status: Verified & Operational</p>
        </div>
        <p style="font-size: 12px; color: #94a3b8; margin-top: 20px;">
            Smart Classroom Attendance System • Automated Dispatch
        </p>
    </div>
    """

    print(f"Sending message to {to_email}...")
    res = email_manager._send_brevo_request(
        to_email=to_email,
        to_name=to_name,
        subject=subject,
        html_content=html_content,
        text_content=text_content,
    )
    print("Result:", res)
    return res


if __name__ == "__main__":
    send_message()
