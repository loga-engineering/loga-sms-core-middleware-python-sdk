import base64
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
import requests

from loga_sms_sdk import (BatchMessage, LogaSmsApiError, LogaSmsClient, MessageSearch, SendMessageRequest,
                          SmsPriority)
from tests.fake_transport import FakeTransport, session_with

MESSAGE = {
    "messageId": "LOGA-SMS-20261207-101530-8F2A4C7E",
    "status": "QUEUED",
    "receiverAddress": "+22374007045",
    "senderName": "LOGA",
    "priority": "TRANSACTION",
    "route": "LOCAL",
    "segments": 1,
    "encoding": "GSM7",
    "clientReference": "order-42",
    "metadata": {"orderId": "42"},
    "createdAt": "2026-12-07T10:15:30.123456789Z",
    "updatedAt": "2026-12-07T10:15:30Z",
}


def token(value="token-1"):
    return {"access_token": value, "token_type": "Bearer", "expires_in": 3600}


def problem(status, code, **extra):
    return {"type": "about:blank", "title": "Error", "status": status, "detail": "Detail", "code": code,
            "traceId": "trace-1", **extra}


def client(transport, token_url=None):
    return LogaSmsClient(client_id="my client", client_secret="s:cret", api_key="api-key",
                         base_url="https://api.test", default_sender_name="LOGA", token_url=token_url,
                         session=session_with(transport))


def test_send_message_uses_basic_auth_and_reports_replay():
    transport = FakeTransport().reply(200, token()).reply(200, MESSAGE, {"Idempotency-Replayed": "true"})

    message = client(transport).send_message(
        SendMessageRequest("+22374007045", "Bonjour", priority=SmsPriority.TRANSACTION, client_reference="order-42"),
        idempotency_key="key-1")

    assert message.message_id == "LOGA-SMS-20261207-101530-8F2A4C7E"
    assert message.replayed is True
    assert message.metadata == {"orderId": "42"}
    assert message.created_at == datetime(2026, 12, 7, 10, 15, 30, 123456, tzinfo=timezone.utc)

    token_request, send_request = transport.requests
    assert urlparse(token_request.url).path == "/oauth/v2/token"
    assert token_request.headers["Authorization"] == "Basic " + base64.b64encode(b"my%20client:s%3Acret").decode()
    assert token_request.body == "grant_type=client_credentials"

    assert urlparse(send_request.url).path == "/api/smsmessaging/v2/messages"
    assert send_request.headers["Authorization"] == "Bearer token-1"
    assert send_request.headers["Idempotency-Key"] == "key-1"
    assert send_request.headers["X-API-KEY"] == "api-key"
    assert json.loads(send_request.body) == {
        "receiverAddress": "+22374007045", "message": "Bonjour", "priority": "TRANSACTION",
        "clientReference": "order-42", "senderName": "LOGA",
    }


def test_legacy_token_url_keeps_form_credentials():
    transport = FakeTransport().reply(200, token()).reply(200, MESSAGE)

    client(transport, token_url="https://api.test/oauth/v1/token").get_message("LOGA-SMS-1")

    token_request = transport.requests[0]
    assert parse_qs(token_request.body) == {"grant_type": ["client_credentials"], "clientId": ["my client"],
                                            "clientSecret": ["s:cret"]}
    assert "Authorization" not in token_request.headers


def test_problem_details_become_typed_error():
    errors = [{"field": "receiverAddress", "message": "must be a valid phone number"}]
    transport = FakeTransport().reply(200, token()).reply(400, problem(400, "INVALID_REQUEST", errors=errors))

    with pytest.raises(LogaSmsApiError) as raised:
        client(transport).send_message({"receiverAddress": "abc", "message": "Bonjour"})

    error = raised.value
    assert (error.status, error.code, error.trace_id) == (400, "INVALID_REQUEST", "trace-1")
    assert error.errors[0].field == "receiverAddress"
    assert not error.retryable
    assert isinstance(error, requests.HTTPError)


def test_rate_limit_exposes_retry_after():
    transport = FakeTransport().reply(200, token()).reply(429, problem(429, "RATE_LIMIT_EXCEEDED"),
                                                          {"Retry-After": "17"})

    with pytest.raises(LogaSmsApiError) as raised:
        client(transport).get_account()

    assert raised.value.retry_after == 17
    assert raised.value.retryable


def test_expired_token_is_refreshed_once():
    transport = (FakeTransport().reply(200, token("token-1")).reply(401, {"error": "invalid_token"})
                 .reply(200, token("token-2")).reply(200, MESSAGE))

    client(transport).get_message("LOGA-SMS-1")

    assert len(transport.requests) == 4
    assert transport.requests[3].headers["Authorization"] == "Bearer token-2"


def test_v1_errors_keep_http_error():
    transport = FakeTransport().reply(200, token()).reply(400, {"message": "Invalid phone number"})

    with pytest.raises(requests.HTTPError) as raised:
        client(transport).send("abc", "Bonjour")

    assert not isinstance(raised.value, LogaSmsApiError)


def test_v1_status_ignores_unknown_fields():
    transport = FakeTransport().reply(200, token()).reply(200, {
        "externalRefNo": "LOGA-SMS-1", "status": "SENT", "receiverAddress": "+22374007045",
        "createdAt": "2026-12-07T10:15:30Z", "updatedAt": "2026-12-07T10:15:35Z", "message": "ok", "extra": 1})

    status = client(transport).check_status("LOGA-SMS-1")

    assert status.status == "SENT"


def test_search_and_batch():
    page = {"items": [MESSAGE], "page": 0, "size": 5, "totalItems": 6, "totalPages": 2}
    batch = {"accepted": 1, "rejected": 1, "results": [
        {"index": 0, "idempotencyKey": "k1", "httpStatus": 202, "result": MESSAGE},
        {"index": 1, "idempotencyKey": "k2", "httpStatus": 400, "problem": problem(400, "INVALID_REQUEST")},
    ]}
    transport = FakeTransport().reply(200, token()).reply(200, page).reply(207, batch)
    sms = client(transport)

    result = sms.search_messages(MessageSearch(status="SENT", size=5,
                                               from_=datetime(2026, 12, 7, 11, tzinfo=timezone(timedelta(hours=1)))))
    assert result.has_next
    assert result.items[0].client_reference == "order-42"
    assert parse_qs(urlparse(transport.requests[1].url).query) == {
        "status": ["SENT"], "from": ["2026-12-07T10:00:00Z"], "size": ["5"]}

    response = sms.send_batch([
        BatchMessage("k1", SendMessageRequest("+22374007045", "Un")),
        BatchMessage("k2", SendMessageRequest("abc", "Deux")),
    ])
    assert response.results[0].accepted
    assert not response.results[1].accepted
    sent = json.loads(transport.requests[2].body)
    assert sent["messages"][1]["idempotencyKey"] == "k2"
    assert sent["messages"][1]["senderName"] == "LOGA"
