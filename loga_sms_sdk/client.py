import os
import uuid
from dataclasses import fields
from typing import Any, Dict, Mapping, Optional, Sequence, Type, TypeVar, Union
from urllib.parse import quote

import requests

from .auth import TokenManager
from .errors import LogaSmsApiError, LogaSmsError
from .retry import RetryPolicy, call_with_retry, resolve_policy
from .models import SmsPriority, SMSSendResponse, SmsStatusResponse
from .models.v2 import (Account, BatchMessage, BatchSendResponse, Message, MessagePage, MessageSearch,
                        SendMessageRequest)

__version__ = "2.0.0"

DEFAULT_BASE_URL = "https://api.sms.loga-apps.com"
V1_PREFIX = "/api/smsmessaging/v1"
V2_PREFIX = "/api/smsmessaging/v2"

T = TypeVar("T")


DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_CONNECT_TIMEOUT_SECONDS = 10.0


def _seconds(option: str, value: Optional[float], env_name: str, default: float) -> float:
    if value is not None:
        if value <= 0:
            raise ValueError(f"{option} must be a positive number of seconds")
        return float(value)
    raw = (os.getenv(env_name) or "").strip()
    if not raw:
        return default
    if not raw.isdigit() or int(raw) <= 0:
        raise ValueError(f"{env_name} must be a positive number of milliseconds, got: {raw}")
    return int(raw) / 1000


class LogaSmsClient:
    def __init__(self,
                 client_id: Optional[str] = None,
                 client_secret: Optional[str] = None,
                 api_key: Optional[str] = None,
                 base_url: Optional[str] = None,
                 default_sender_name: Optional[str] = None,
                 default_callback_url: Optional[str] = None,
                 timeout: Optional[float] = None,
                 token_url: Optional[str] = None,
                 session: Optional[requests.Session] = None,
                 connect_timeout: Optional[float] = None,
                 max_retries: Optional[int] = None):
        self.client_id = client_id or os.getenv("LOGA_SMS_CLIENT_ID")
        self.client_secret = client_secret or os.getenv("LOGA_SMS_CLIENT_SECRET")
        self.api_key = api_key or os.getenv("LOGA_SMS_API_KEY")
        self.base_url = (base_url or os.getenv("LOGA_SMS_BASE_URL") or DEFAULT_BASE_URL).rstrip('/')
        self.token_url = token_url or os.getenv("LOGA_SMS_TOKEN_URL") or f"{self.base_url}/oauth/v2/token"
        self.default_sender_name = default_sender_name or os.getenv("LOGA_SMS_DEFAULT_SENDER_NAME")
        self.default_callback_url = default_callback_url or os.getenv("LOGA_SMS_DEFAULT_CALLBACK_URL")
        self.timeout = _seconds("timeout", timeout, "LOGA_SMS_TIMEOUT_MS", DEFAULT_TIMEOUT_SECONDS)
        self.connect_timeout = _seconds("connect_timeout", connect_timeout, "LOGA_SMS_CONNECT_TIMEOUT_MS",
                                        DEFAULT_CONNECT_TIMEOUT_SECONDS)
        self.retry_policy: RetryPolicy = resolve_policy(max_retries)

        if not self.api_key:
            raise ValueError("LOGA SMS API Key is required")

        self.session = session or requests.Session()
        self.session.headers.update({
            "Accept": "application/json",
            "User-Agent": f"loga-sms-python-sdk/{__version__}",
        })
        self._tokens: Optional[TokenManager] = None
        if self.client_id and self.client_secret:
            self._tokens = TokenManager(self.session, self.token_url, self.client_id, self.client_secret,
                                        (self.connect_timeout, self.timeout), self.retry_policy)

    def send(self,
             to: str,
             message: str,
             priority: SmsPriority = SmsPriority.QUEUED,
             sender_name: Optional[str] = None,
             callback_url: Optional[str] = None,
             idempotency_key: Optional[str] = None) -> SMSSendResponse:
        payload = {
            "receiverAddress": to,
            "message": message,
            "priority": priority.value,
            "senderName": sender_name or self.default_sender_name,
            "callbackUrl": callback_url or self.default_callback_url,
        }
        response = self._execute("POST", f"{V1_PREFIX}/outbound/send",
                                 json={k: v for k, v in payload.items() if v is not None},
                                 headers={"Idempotency-Key": idempotency_key or str(uuid.uuid4())})
        return _known(SMSSendResponse, response.json())

    def check_status(self, external_ref_no: Optional[str] = None,
                     idempotency_key: Optional[str] = None) -> SmsStatusResponse:
        if not external_ref_no and not idempotency_key:
            raise ValueError("Either externalRefNo or idempotencyKey is required")

        params = {"externalRefNo": external_ref_no} if external_ref_no else {"idempotencyKey": idempotency_key}
        response = self._execute("GET", f"{V1_PREFIX}/status", params=params)
        return _known(SmsStatusResponse, response.json())

    def send_message(self, request: Union[SendMessageRequest, Mapping[str, Any]],
                     idempotency_key: Optional[str] = None) -> Message:
        response = self._execute("POST", f"{V2_PREFIX}/messages",
                                 json=self._with_defaults(_request_payload(request)),
                                 headers={"Idempotency-Key": idempotency_key or str(uuid.uuid4())})
        return Message.from_dict(response.json(), replayed=response.headers.get("Idempotency-Replayed") == "true")

    def send_batch(self, messages: Sequence[BatchMessage]) -> BatchSendResponse:
        if not messages:
            raise ValueError("messages cannot be empty")

        items = [self._with_defaults(message.to_dict()) for message in messages]
        response = self._execute("POST", f"{V2_PREFIX}/messages/batch", json={"messages": items})
        return BatchSendResponse.from_dict(response.json())

    def get_message(self, message_id: str) -> Message:
        if not message_id:
            raise ValueError("message_id is required")

        response = self._execute("GET", f"{V2_PREFIX}/messages/{quote(message_id, safe='')}")
        return Message.from_dict(response.json())

    def search_messages(self, search: Optional[MessageSearch] = None, **criteria: Any) -> MessagePage:
        search = search or MessageSearch(**criteria)
        response = self._execute("GET", f"{V2_PREFIX}/messages", params=search.to_params())
        return MessagePage.from_dict(response.json())

    def get_account(self) -> Account:
        return Account.from_dict(self._execute("GET", f"{V2_PREFIX}/account").json())

    def _execute(self, method: str, path: str, headers: Optional[Dict[str, str]] = None,
                 **kwargs: Any) -> requests.Response:
        replay_safe = method == "GET" or "Idempotency-Key" in (headers or {}) or path.endswith("/messages/batch")

        def send() -> requests.Response:
            response = self.session.request(method, self.base_url + path, headers=self._headers(headers),
                                            timeout=(self.connect_timeout, self.timeout), **kwargs)
            response.raise_for_status()
            return response

        def attempt() -> requests.Response:
            return call_with_retry(send, replay_safe, self.retry_policy)

        try:
            try:
                return attempt()
            except requests.HTTPError as error:
                if self._tokens is None or _status(error) != 401:
                    raise
                self._tokens.invalidate()
                return attempt()
        except requests.HTTPError as error:
            raise _normalize(error) from error

    def _headers(self, extra: Optional[Dict[str, str]]) -> Dict[str, str]:
        headers = {"X-API-KEY": self.api_key, **(extra or {})}
        if self._tokens is not None:
            headers["Authorization"] = f"Bearer {self._tokens.get_access_token()}"
        return headers

    def _with_defaults(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if self.default_sender_name:
            payload.setdefault("senderName", self.default_sender_name)
        if self.default_callback_url:
            payload.setdefault("callbackUrl", self.default_callback_url)
        return payload


def _request_payload(request: Union[SendMessageRequest, Mapping[str, Any]]) -> Dict[str, Any]:
    if isinstance(request, SendMessageRequest):
        return request.to_dict()
    return {key: value for key, value in request.items() if value is not None}


def _known(cls: Type[T], data: Mapping[str, Any]) -> T:
    names = {f.name for f in fields(cls)}
    return cls(**{key: value for key, value in data.items() if key in names})


def _status(error: requests.HTTPError) -> Optional[int]:
    return error.response.status_code if error.response is not None else None


def _normalize(error: requests.HTTPError) -> Exception:
    response = error.response
    if response is None:
        return error
    try:
        body = response.json()
    except ValueError:
        return error
    if not LogaSmsApiError.is_problem(body):
        return error
    retry_after = response.headers.get("Retry-After", "")
    return LogaSmsApiError(body, response=response, retry_after=int(retry_after) if retry_after.isdigit() else None)


__all__ = ["LogaSmsClient", "LogaSmsError", "LogaSmsApiError"]
