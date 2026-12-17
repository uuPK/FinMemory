"""Immutable input, candidate evidence and write decisions for monthly plans."""
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal


@dataclass(frozen=True)
class Message:
    message_id: str
    user_id: str
    role: str
    text: str
    sent_at: datetime  # original timestamp in the user's local offset

    def __post_init__(self):
        if not self.message_id.strip() or not self.user_id.strip():
            raise ValueError("Message and user IDs are required")
        if self.sent_at.utcoffset() is None:
            raise ValueError("sent_at must include the original local UTC offset")


@dataclass(frozen=True)
class Plan:
    plan_id: str
    user_id: str
    goal: str
    amount_fen: int  # Legacy field name. Integer minor units of currency (JPY uses whole yen).
    currency: str = "CNY"
    frequency: str = "monthly"

    def __post_init__(self):
        if not all(x.strip() for x in (self.plan_id, self.user_id, self.goal)):
            raise ValueError("Plan ID, owner and goal are required")
        if type(self.amount_fen) is not int or self.amount_fen < 0:
            raise ValueError("Plan amount must be a nonnegative integer in minor units")


@dataclass(frozen=True)
class Evidence:
    field: str
    quote: str
    start: int
    end: int  # exclusive character offset in the original message


@dataclass(frozen=True)
class Candidate:
    message_id: str
    user_id: str
    role: str
    sent_at: datetime
    plan_id: str | None
    goal: str | None
    operation: str | None
    amount_fen: int | None  # for add, the increment, never the resulting total
    currency: str | None
    currency_source: str | None
    frequency: str | None
    frequency_source: str | None
    start: date | None
    end: date | None  # exclusive, None for open-ended or unresolved terms
    evidence: tuple[Evidence, ...]
    missing: tuple[str, ...]


@dataclass(frozen=True)
class Decision:
    action: Literal["allow", "clarify", "skip", "error"]
    reason: str
    detail: str
    change: Candidate | None = None

    def __post_init__(self):
        if (self.action == "allow") != (self.change is not None):
            raise ValueError("Only allowed decisions carry a change")
