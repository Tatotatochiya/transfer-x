import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.marketing.models import ContactRequestKind

# The form's six roles (marketing-page §6.11), as the visitor sees them.
ROLES = ("Sporting director", "Head of recruitment", "Finance", "Owner or board", "Agent or intermediary", "Other")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _clean(value: str | None, *, keep_newlines: bool = False) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if _CONTROL.search(value) or (not keep_newlines and ("\n" in value or "\r" in value)):
        raise ValueError("contains characters that aren't allowed")
    return value or None


class ContactRequestCreate(BaseModel):
    kind: ContactRequestKind = ContactRequestKind.DEMO
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr = Field(max_length=254)
    organisation: str = Field(min_length=2, max_length=160)
    role: Literal[ROLES] | None = None  # type: ignore[valid-type]
    message: str | None = Field(default=None, max_length=2000)
    # The honeypot: hidden from people, filled in by bots.
    website: str | None = None

    @field_validator("name", "organisation", mode="before")
    @classmethod
    def _one_line(cls, v):
        return _clean(v) if isinstance(v, str) else v

    @field_validator("message", mode="before")
    @classmethod
    def _text(cls, v):
        return _clean(v, keep_newlines=True) if isinstance(v, str) else v

    @field_validator("role", mode="before")
    @classmethod
    def _blank_role(cls, v):
        return None if isinstance(v, str) and not v.strip() else v

    def missing_for_kind(self) -> list[dict]:
        """The fields this kind requires, as FastAPI field errors, so the form
        can show each under its field: a role to book a demo, a message to get
        in touch."""
        errors = []
        if self.kind == ContactRequestKind.DEMO and not self.role:
            errors.append({"loc": ["body", "role"], "msg": "Choose your role", "type": "missing"})
        if self.kind == ContactRequestKind.CONTACT and not self.message:
            errors.append({"loc": ["body", "message"], "msg": "Tell us how we can help", "type": "missing"})
        return errors


class ContactRequestResponse(BaseModel):
    """The admin list's row (§9.3). Never returned by the public endpoint."""
    model_config = {"from_attributes": True}

    id: uuid.UUID
    kind: ContactRequestKind
    name: str
    email: str
    organisation: str
    role: str | None
    message: str | None
    created_at: datetime
    handled_at: datetime | None


class ContactRequestPage(BaseModel):
    items: list[ContactRequestResponse]
    total: int
    page: int
    page_size: int
