from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Mapping, Optional, Union

from . import SmsPriority


class MessageStatus(str, Enum):
    PENDING = "PENDING"
    QUEUED = "QUEUED"
    SENT = "SENT"
    FAILED = "FAILED"
    ERROR = "ERROR"


FINAL_STATUSES = frozenset({MessageStatus.SENT.value, MessageStatus.FAILED.value, MessageStatus.ERROR.value})
UNLIMITED = -1


def parse_instant(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    text = value.replace("Z", "+00:00")
    if "." in text:
        head, _, tail = text.partition(".")
        count = len(tail) - len(tail.lstrip("0123456789"))
        text = f"{head}.{tail[:count][:6].ljust(6, '0')}{tail[count:]}"
    return datetime.fromisoformat(text)


def _value(item: Union[str, Enum, None]) -> Optional[str]:
    return item.value if isinstance(item, Enum) else item


@dataclass(frozen=True)
class FieldError:
    field: str
    message: str

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "FieldError":
        return cls(field=str(data.get("field", "")), message=str(data.get("message", "")))


@dataclass(frozen=True)
class MessageError:
    code: str
    message: Optional[str] = None
    provider_code: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "MessageError":
        return cls(code=str(data.get("code", "")), message=data.get("message"), provider_code=data.get("providerCode"))


@dataclass(frozen=True)
class Message:
    message_id: str
    status: str
    receiver_address: str
    priority: str
    sender_name: Optional[str] = None
    route: Optional[str] = None
    segments: Optional[int] = None
    encoding: Optional[str] = None
    client_reference: Optional[str] = None
    metadata: Dict[str, str] = field(default_factory=dict)
    error: Optional[MessageError] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    sent_at: Optional[datetime] = None
    replayed: bool = False

    @property
    def is_final(self) -> bool:
        return self.status in FINAL_STATUSES

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], replayed: bool = False) -> "Message":
        return cls(
            message_id=str(data.get("messageId", "")),
            status=str(data.get("status", "")),
            receiver_address=str(data.get("receiverAddress", "")),
            priority=str(data.get("priority", "")),
            sender_name=data.get("senderName"),
            route=data.get("route"),
            segments=data.get("segments"),
            encoding=data.get("encoding"),
            client_reference=data.get("clientReference"),
            metadata=dict(data.get("metadata") or {}),
            error=MessageError.from_dict(data["error"]) if data.get("error") else None,
            created_at=parse_instant(data.get("createdAt")),
            updated_at=parse_instant(data.get("updatedAt")),
            sent_at=parse_instant(data.get("sentAt")),
            replayed=replayed,
        )


@dataclass(frozen=True)
class MessagePage:
    items: List[Message]
    page: int
    size: int
    total_items: int
    total_pages: int

    @property
    def has_next(self) -> bool:
        return self.page + 1 < self.total_pages

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "MessagePage":
        return cls(
            items=[Message.from_dict(item) for item in data.get("items") or []],
            page=int(data.get("page", 0)),
            size=int(data.get("size", 0)),
            total_items=int(data.get("totalItems", 0)),
            total_pages=int(data.get("totalPages", 0)),
        )


@dataclass(frozen=True)
class BatchItemResult:
    index: int
    idempotency_key: str
    http_status: int
    result: Optional[Message] = None
    problem: Optional[Dict[str, Any]] = None

    @property
    def accepted(self) -> bool:
        return self.result is not None and 200 <= self.http_status < 300

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "BatchItemResult":
        return cls(
            index=int(data.get("index", 0)),
            idempotency_key=str(data.get("idempotencyKey", "")),
            http_status=int(data.get("httpStatus", 0)),
            result=Message.from_dict(data["result"]) if data.get("result") else None,
            problem=data.get("problem"),
        )


@dataclass(frozen=True)
class BatchSendResponse:
    accepted: int
    rejected: int
    results: List[BatchItemResult]

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "BatchSendResponse":
        return cls(
            accepted=int(data.get("accepted", 0)),
            rejected=int(data.get("rejected", 0)),
            results=[BatchItemResult.from_dict(item) for item in data.get("results") or []],
        )


@dataclass(frozen=True)
class RateLimits:
    per_minute: int
    per_hour: int
    per_day: int


@dataclass(frozen=True)
class Usage:
    minute: int
    hour: int
    day: int


@dataclass(frozen=True)
class Account:
    client_id: str
    application_name: str
    billing: str
    scopes: List[str]
    rate_limits: RateLimits
    usage: Usage
    allowed_priorities: List[str] = field(default_factory=list)

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes

    def allows_priority(self, priority: Union[SmsPriority, str]) -> bool:
        value = (priority.value if isinstance(priority, SmsPriority) else str(priority)).upper()
        return ("CAMPAIGN" if value == "QUEUED" else value) in self.allowed_priorities

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Account":
        limits = data.get("rateLimits") or {}
        usage = data.get("usage") or {}
        return cls(
            client_id=str(data.get("clientId", "")),
            application_name=str(data.get("applicationName", "")),
            billing=str(data.get("billing", "")),
            scopes=list(data.get("scopes") or []),
            rate_limits=RateLimits(int(limits.get("perMinute", UNLIMITED)), int(limits.get("perHour", UNLIMITED)),
                                   int(limits.get("perDay", UNLIMITED))),
            usage=Usage(int(usage.get("minute", 0)), int(usage.get("hour", 0)), int(usage.get("day", 0))),
            allowed_priorities=[str(value).upper() for value in (data.get("allowedPriorities") or [])],
        )


@dataclass(frozen=True)
class SendMessageRequest:
    receiver_address: str
    message: str
    sender_name: Optional[str] = None
    priority: Union[SmsPriority, str, None] = None
    client_reference: Optional[str] = None
    metadata: Optional[Dict[str, str]] = None
    callback_url: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        payload = {
            "receiverAddress": self.receiver_address,
            "message": self.message,
            "senderName": self.sender_name,
            "priority": _value(self.priority),
            "clientReference": self.client_reference,
            "metadata": self.metadata,
            "callbackUrl": self.callback_url,
        }
        return {key: value for key, value in payload.items() if value is not None}


@dataclass(frozen=True)
class BatchMessage:
    idempotency_key: str
    request: SendMessageRequest

    def to_dict(self) -> Dict[str, Any]:
        return {"idempotencyKey": self.idempotency_key, **self.request.to_dict()}


@dataclass(frozen=True)
class MessageSearch:
    idempotency_key: Optional[str] = None
    client_reference: Optional[str] = None
    status: Union[MessageStatus, str, None] = None
    receiver_address: Optional[str] = None
    from_: Optional[datetime] = None
    until: Optional[datetime] = None
    page: Optional[int] = None
    size: Optional[int] = None

    def to_params(self) -> Dict[str, str]:
        params = {
            "idempotencyKey": self.idempotency_key,
            "clientReference": self.client_reference,
            "status": _value(self.status),
            "receiverAddress": self.receiver_address,
            "from": _instant(self.from_),
            "until": _instant(self.until),
            "page": self.page,
            "size": self.size,
        }
        return {key: str(value) for key, value in params.items() if value is not None and value != ""}


def _instant(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    if value.tzinfo is None:
        raise ValueError("MessageSearch dates must be timezone-aware")
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class WebhookEvent:
    MESSAGE_SENT = "sms.message.sent"
    MESSAGE_FAILED = "sms.message.failed"
    MESSAGE_UPDATED = "sms.message.updated"

    event_id: str
    event_type: str
    api_version: str
    created_at: Optional[datetime]
    data: Message

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "WebhookEvent":
        return cls(
            event_id=str(payload.get("eventId", "")),
            event_type=str(payload.get("eventType", "")),
            api_version=str(payload.get("apiVersion", "")),
            created_at=parse_instant(payload.get("createdAt")),
            data=Message.from_dict(payload.get("data") or {}),
        )
