"""Sends exhibitor sign-in codes by email (Gmail SMTP). Moved from the legacy auth.py."""

import logging
import smtplib
from email.message import EmailMessage

from core.config import get_settings

logger = logging.getLogger(__name__)

SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 465


class EmailService:
    def __init__(self) -> None:
        settings = get_settings()
        self.sender_email = settings.smtp_email
        self._sender_password = settings.smtp_password

    def send_otp(self, receiver_email: str, otp: str) -> bool:
        """Send the code. Runs after the response; failures are logged, never with the code."""
        try:
            msg = EmailMessage()

            msg.set_content(f"""
Hello,

Your Lumira Exhibitor Portal verification code is:

{otp}

This code will expire in 5 minutes.

If you didn't request this code, please ignore this email.

Best regards,
Lumira Team
            """)

            # HTML version (optional, nicer looking)
            msg.add_alternative(
                f"""
<html>
  <body style="font-family: Arial, sans-serif; padding: 20px; background-color: #f4f4f4;">
    <div style="max-width: 600px; margin: 0 auto; background: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 10px rgba(0,0,0,0.1);">
      <h2 style="color: #7c3aed; margin-bottom: 20px;">Lumira Exhibitor Portal</h2>
      <p style="font-size: 16px; color: #333;">Hello,</p>
      <p style="font-size: 16px; color: #333;">Your verification code is:</p>
      <div style="background: #f0f0f0; padding: 20px; text-align: center; font-size: 32px; font-weight: bold; letter-spacing: 8px; color: #7c3aed; border-radius: 5px; margin: 20px 0;">
        {otp}
      </div>
      <p style="font-size: 14px; color: #666;">This code will expire in 5 minutes.</p>
      <p style="font-size: 14px; color: #666;">If you didn't request this code, please ignore this email.</p>
      <hr style="margin: 30px 0; border: none; border-top: 1px solid #ddd;">
      <p style="font-size: 12px; color: #999;">Best regards,<br>Lumira Team</p>
    </div>
  </body>
</html>
            """,
                subtype="html",
            )

            msg["Subject"] = "Your Lumira exhibitor Verification Code"
            msg["From"] = f"Lumira <{self.sender_email}>"
            msg["To"] = receiver_email
            with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT) as smtp:
                smtp.login(self.sender_email, self._sender_password.get_secret_value())
                smtp.send_message(msg)
        except Exception as exc:
            logger.error(
                "sign-in code email failed",
                extra={"fields": {"error": type(exc).__name__}},
            )
            return False
        logger.info("sign-in code email sent")
        return True
