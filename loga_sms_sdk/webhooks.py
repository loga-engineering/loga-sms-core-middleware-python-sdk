import hashlib
import hmac
import json
import time
from typing import Any, Mapping, Optional, Union

from .errors import LogaSmsError
from .models.v2 import WebhookEvent

SIGNATURE_HEADER = "Loga-Signature"
TIMESTAMP_HEADER = "Loga-Timestamp"
EVENT_ID_HEADER = "Loga-Event-Id"
DEFAULT_TOLERANCE_SECONDS = 300

RawBody = Union[bytes, str]


def sign_webhook_payload(api_key: str, timestamp: int, raw_body: RawBody) -> str:
    digest = hmac.new(api_key.encode(), f"{timestamp}.".encode() + _bytes(raw_body), hashlib.sha256).hexdigest()
    return "v1=" + digest


def verify_webhook_signature(raw_body: RawBody, headers: Mapping[str, Any], api_key: str,
                             tolerance_seconds: int = DEFAULT_TOLERANCE_SECONDS, now: Optional[float] = None) -> bool:
    signature = _header(headers, SIGNATURE_HEADER)
    timestamp = _header(headers, TIMESTAMP_HEADER)
    if not raw_body or not api_key or not signature or not timestamp or not timestamp.isdigit():
        return False
    current = time.time() if now is None else now
    if abs(current - int(timestamp)) > tolerance_seconds:
        return False
    return hmac.compare_digest(sign_webhook_payload(api_key, int(timestamp), raw_body), signature)


def parse_webhook_event(raw_body: RawBody) -> WebhookEvent:
    payload = json.loads(_bytes(raw_body))
    if not isinstance(payload, dict):
        raise LogaSmsError("Webhook body is not a JSON object")
    return WebhookEvent.from_dict(payload)


def _bytes(raw_body: RawBody) -> bytes:
    return raw_body.encode() if isinstance(raw_body, str) else raw_body


def _header(headers: Mapping[str, Any], name: str) -> Optional[str]:
    wanted = name.lower()
    for key, value in headers.items():
        normalized = str(key).lower()
        if normalized.startswith("http_"):
            normalized = normalized[5:]
        if normalized.replace("_", "-") == wanted:
            if isinstance(value, (list, tuple)):
                value = value[0] if value else None
            return str(value).strip() if value is not None else None
    return None
