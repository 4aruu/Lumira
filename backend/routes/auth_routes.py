"""Exhibitor sign-in: request a code by email, then trade it for an access token."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy.orm import sessionmaker

from core.config import Settings, get_settings
from core.ratelimit import ip_limit
from core.security import TOKEN_LIFETIME, create_access_token
from db.engine import get_engine
from models.schemas import OTPGenerateRequest, OTPVerifyRequest
from services.email import EmailService
from services.otp import EMAIL_WINDOW, InvalidCode, OtpService, TooManyRequests

router = APIRouter()

GENERIC_MESSAGE = "If this email is registered, a code was sent."


def get_otp_service(settings: Annotated[Settings, Depends(get_settings)]) -> OtpService:
    return OtpService(sessionmaker(bind=get_engine()), settings)


def get_email_service() -> EmailService:
    return EmailService()


@router.post("/api/auth/otp/generate")
@ip_limit("rate_limit_otp_generate_ip")
def generate_otp(
    request: Request,
    body: OTPGenerateRequest,
    background_tasks: BackgroundTasks,
    otps: Annotated[OtpService, Depends(get_otp_service)],
    email_service: Annotated[EmailService, Depends(get_email_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict:
    try:
        otp_id, code = otps.issue(body.email)
    except TooManyRequests:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many requests. Please wait a moment and try again.",
            headers={"Retry-After": str(int(EMAIL_WINDOW.total_seconds()))},
        ) from None
    # Sent after the response, and only to listed emails; the response is identical either way.
    if body.email in settings.exhibitor_emails:
        background_tasks.add_task(email_service.send_otp, body.email, code)
    return {"success": True, "message": GENERIC_MESSAGE, "session_id": otp_id}


@router.post("/api/auth/otp/verify")
@ip_limit("rate_limit_otp_verify_ip")
def verify_otp(
    request: Request,
    body: OTPVerifyRequest,
    otps: Annotated[OtpService, Depends(get_otp_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict:
    try:
        email = otps.verify(body.session_id, body.otp)
    except InvalidCode:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired code") from None
    return {
        "success": True,
        "email": email,
        "access_token": create_access_token(email, settings),
        "token_type": "bearer",
        "expires_in": int(TOKEN_LIFETIME.total_seconds()),
    }
