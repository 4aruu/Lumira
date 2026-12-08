from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from core.config import EMAIL_PATTERN


def _check_email(value: str) -> str:
    if not EMAIL_PATTERN.fullmatch(value):
        raise ValueError("must be a valid email address")
    return value


Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_lower=True, min_length=3, max_length=254),
    AfterValidator(_check_email),
]


class ChatRequest(BaseModel):
    message: str
    active_file: str | None = None
    session_id: str | None = None  # visitor session — scopes conversation memory


class OTPGenerateRequest(BaseModel):
    email: Email


class OTPVerifyRequest(BaseModel):
    session_id: str = Field(pattern=r"^[0-9a-f]{32}$")  # the sign-in code's id (Otp.id)
    otp: str = Field(pattern=r"^[0-9]{6}$")


class SessionStartRequest(BaseModel):
    session_id: str
    project: str


class SessionHeartbeatRequest(BaseModel):
    session_id: str
    project: str  # US6: the file the visitor page shows
