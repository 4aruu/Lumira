from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from core.config import EMAIL_PATTERN
from core.ratelimit import SESSION_ID_PATTERN


def _check_email(value: str) -> str:
    if not EMAIL_PATTERN.fullmatch(value):
        raise ValueError("must be a valid email address")
    return value


Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_lower=True, min_length=3, max_length=254),
    AfterValidator(_check_email),
]

# Same shape as the X-Session-ID header the rate limiter accepts (data-model.md).
SessionId = Annotated[str, StringConstraints(pattern=f"^{SESSION_ID_PATTERN.pattern}$")]
ProjectName = Annotated[str, StringConstraints(min_length=1, max_length=255)]
MAX_TEXT_LENGTH = 1000


class ChatRequest(BaseModel):
    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TEXT_LENGTH)
    ]
    active_file: Annotated[str, StringConstraints(max_length=255)] | None = None
    session_id: SessionId | None = None  # visitor session — scopes conversation memory


class OTPGenerateRequest(BaseModel):
    email: Email


class OTPVerifyRequest(BaseModel):
    session_id: str = Field(pattern=r"^[0-9a-f]{32}$")  # the sign-in code's id (Otp.id)
    otp: str = Field(pattern=r"^[0-9]{6}$")


class SessionStartRequest(BaseModel):
    session_id: SessionId
    project: ProjectName


class SessionHeartbeatRequest(BaseModel):
    session_id: SessionId
    project: ProjectName  # US6: the file the visitor page shows
