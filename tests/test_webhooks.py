import pytest

from loga_sms_sdk import WebhookEvent, parse_webhook_event, sign_webhook_payload, verify_webhook_signature

API_KEY = "test-api-key"
TIMESTAMP = 1765102530
BODY = ('{"eventId":"0b6f5f1e","eventType":"sms.message.sent","apiVersion":"2",'
        '"createdAt":"2026-12-07T10:15:35Z","data":{"messageId":"LOGA-SMS-1","status":"SENT"}}')
SIGNATURE = "v1=37849b192e2cc466d79ca4fc79bf3573ce3da7eb1ebcd2efde0fb04a3d0c5812"
HEADERS = {"Loga-Signature": SIGNATURE, "Loga-Timestamp": str(TIMESTAMP)}


def test_sign_matches_reference_vector():
    assert sign_webhook_payload(API_KEY, TIMESTAMP, BODY) == SIGNATURE
    assert sign_webhook_payload(API_KEY, TIMESTAMP, BODY.encode()) == SIGNATURE


@pytest.mark.parametrize("headers", [
    HEADERS,
    {"loga-signature": SIGNATURE, "loga-timestamp": str(TIMESTAMP)},
    {"HTTP_LOGA_SIGNATURE": SIGNATURE, "HTTP_LOGA_TIMESTAMP": str(TIMESTAMP)},
])
def test_verifies_common_header_shapes(headers):
    assert verify_webhook_signature(BODY.encode(), headers, API_KEY, now=TIMESTAMP + 10)


def test_rejects_tampered_body_wrong_key_stale_timestamp_and_missing_headers():
    assert not verify_webhook_signature(BODY.replace("SENT", "FAILED"), HEADERS, API_KEY, now=TIMESTAMP)
    assert not verify_webhook_signature(BODY, HEADERS, "other-key", now=TIMESTAMP)
    assert not verify_webhook_signature(BODY, HEADERS, API_KEY, now=TIMESTAMP + 301)
    assert not verify_webhook_signature(BODY, {}, API_KEY, now=TIMESTAMP)


def test_parses_event():
    event = parse_webhook_event(BODY)

    assert event.event_type == WebhookEvent.MESSAGE_SENT
    assert event.data.message_id == "LOGA-SMS-1"
    assert event.data.is_final
