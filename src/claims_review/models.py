
"""Validated data contracts for the claims AI review system."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


def utc_now() -> datetime:
    """Return the current timezone-aware UTC time."""
    return datetime.now(timezone.utc)


class FlagSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class FlagStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    DISMISSED = "dismissed"
    NEEDS_MORE_INFORMATION = "needs_more_information"


class ReviewDecision(str, Enum):
    CONFIRMED = "confirmed"
    NOT_CONFIRMED = "not_confirmed"
    NEEDS_MORE_INFORMATION = "needs_more_information"


class ReviewStatus(str, Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    TIMED_OUT = "timed_out"
    ESCALATED = "escalated"


class DispositionStatus(str, Enum):
    HOLD_FOR_HUMAN = "hold_for_human"
    DO_NOT_TAKE_ADVERSE_ACTION = "do_not_take_adverse_action"
    CONTINUE_WITH_PERMITTED_WORK = "continue_with_permitted_work"
    ADVERSE_ACTION_CONFIRMED = "adverse_action_confirmed"


class ClaimDocument(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(min_length=1)
    document_type: str = Field(min_length=1)
    received: bool
    document_date: datetime | None = None


class ClaimPacket(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    claimant_ref: str = Field(min_length=1)
    claim_type: str = Field(min_length=1)
    incident_date: datetime
    submitted_at: datetime
    summary: str = Field(min_length=1)
    documents: list[ClaimDocument] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("incident_date", "submitted_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Claim dates must include a timezone")
        return value


class EvidenceReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_field: str = Field(min_length=1)
    observed_value: str
    explanation: str = Field(min_length=1)


class ReviewFlag(BaseModel):
    model_config = ConfigDict(extra="forbid")

    flag_id: str = Field(min_length=1)
    claim_id: str = Field(min_length=1)
    category: str = Field(min_length=1)
    severity: FlagSeverity
    description: str = Field(min_length=1)
    evidence: list[EvidenceReference] = Field(min_length=1)
    status: FlagStatus = FlagStatus.PENDING
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("created_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("created_at must include a timezone")
        return value


class ReviewerPrincipal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reviewer_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    role: str = Field(min_length=1)
    authenticated: bool = False
    scopes: list[str] = Field(default_factory=list)


class HumanReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    review_id: str = Field(min_length=1)
    flag_id: str = Field(min_length=1)
    claim_id: str = Field(min_length=1)
    reviewer_id: str = Field(min_length=1)
    decision: ReviewDecision
    reason: str = Field(min_length=5)
    reviewed_at: datetime = Field(default_factory=utc_now)
    status: ReviewStatus = ReviewStatus.COMPLETED

    @field_validator("reviewed_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("reviewed_at must include a timezone")
        return value


class ReviewResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str
    flags: list[ReviewFlag]
    reviews: list[HumanReview] = Field(default_factory=list)
    disposition: DispositionStatus
    explanation: str = Field(min_length=1)
    created_at: datetime = Field(default_factory=utc_now)
