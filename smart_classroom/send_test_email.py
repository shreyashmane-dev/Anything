"""
Quick Brevo Email Verification Script.
Tests sending an email to the faculty recipient: shreyashmane649@gmail.com.
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from email.email_manager import email_manager


def test_faculty_email():
    print("=" * 60)
    print("BREVO EMAIL DISPATCH TEST -> FACULTY")
    print("=" * 60)

    config = email_manager.get_config()
    print(f"Recipient / Faculty : {config['faculty_email']}")
    print(f"Sender Email        : {config['sender_email']}")
    print(f"Sender Name         : {config['sender_name']}")
    print(f"Key Type Detected   : {'SMTP Key (xsmtpsib-...)' if config['api_key'].startswith('xsmtpsib-') else 'REST API Key (xkeysib-...)'}")
    print("\nAttempting delivery...")

    subject = "Smart Classroom Attendance - Brevo Connection Verified!"
    html_content = """
    <div style="font-family: Arial, sans-serif; padding: 20px; color: #1e293b; background: #f8fafc; border-radius: 8px;">
        <h2 style="color: #2563eb;">Smart Classroom Attendance System</h2>
        <p>Dear Faculty,</p>
        <p>This is a verification email confirming that <strong>Brevo Transactional Email delivery is working successfully!</strong></p>
        <div style="background: #ffffff; padding: 15px; border-radius: 6px; border: 1px solid #cbd5e1; margin: 15px 0;">
            <p><strong>System Status:</strong> OPERATIONAL</p>
            <p><strong>Target Recipient:</strong> shreyashmane649@gmail.com</p>
            <p><strong>Database:</strong> SQLite Local</p>
            <p><strong>Hardware:</strong> Arduino UNO + Dual RC522</p>
        </div>
        <p style="color: #64748b; font-size: 12px;">Automated notification from Smart Classroom Attendance System.</p>
    </div>
    """
    text_content = (
        "Smart Classroom Attendance System\n\n"
        "Dear Faculty,\n"
        "This is a verification email confirming that Brevo Transactional Email delivery is working successfully!\n\n"
        "System Status: OPERATIONAL\n"
        "Target Recipient: shreyashmane649@gmail.com"
    )

    res = email_manager._send_brevo_request(
        to_email=config["faculty_email"],
        to_name="Prof. Shreyash Mane",
        subject=subject,
        html_content=html_content,
        text_content=text_content,
    )

    if res.get("success"):
        print("\n>>> SUCCESS! Email was delivered to shreyashmane649@gmail.com! <<<")
        print("Check your inbox (or spam/junk folder) on Gmail.")
    else:
        err = res.get("error", "Unknown error")
        print(f"\n>>> DELIVERY FAILED: {err} <<<")
        if "525" in err or "Unauthorized IP" in err:
            print("\n" + "-" * 60)
            print("HOW TO FIX THIS IN BREVO IN 30 SECONDS:")
            print("1. Go back to your Brevo browser tab (shown in your screenshot).")
            print("2. In the blue box at top, click 'Click here' to authorize your IP.")
            print("3. Enter your current IP address: 152.58.7.192 and click Save/Add.")
            print("4. Re-run this script!")
            print("-" * 60)


if __name__ == "__main__":
    test_faculty_email()
