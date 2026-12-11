# Loga SMS Python SDK

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![PyPI](https://img.shields.io/pypi/v/loga-sms-sdk)](https://pypi.org/project/loga-sms-sdk/)
[![Python >=3.8](https://img.shields.io/pypi/pyversions/loga-sms-sdk)](https://pypi.org/project/loga-sms-sdk/)

**Official Python SDK for the Loga SMS Core Middleware API** — send and track SMS messages programmatically.

## Features

- **API V2**: `send_message`, `send_batch`, `get_message`, `search_messages`, `get_account`
- RFC 9457 problem details mapped to a typed `LogaSmsApiError` (code, field errors, trace id, `Retry-After`)
- Webhook signature verification (`Loga-Signature`, HMAC-SHA256, replay window)
- SMS sending with `INSTANT`, `TRANSACTION`, `CAMPAIGN` priorities (`QUEUED` kept as a V1 alias of `CAMPAIGN`)
- V1 delivery status checking by `external_ref_no` or `idempotency_key`
- OAuth 2.0 client credentials (`/oauth/v2/token`, HTTP Basic) with automatic token refresh + 401 retry
- Idempotency-Key support (header-based, Stripe convention)
- Environment variable or constructor configuration
- Configurable HTTP timeout
- Type-annotated models (dataclasses)
- Python 3.8+ compatible

## Table of Contents

- [Installation](#installation)
- [Quick Start](#quick-start)
- [Configuration](#configuration)
- [Usage](#usage)
- [API V2](#api-v2)
- [Webhooks](#webhooks)
- [Versioning and support](#versioning-and-support)
- [Migrating from 1.x](#migrating-from-1x)
- [API Reference](#api-reference)
- [Examples](#examples)
- [Contributing](#contributing)
- [License](#license)

## Installation

```bash
pip install loga-sms-sdk
```

## Quick Start

```python
from loga_sms_sdk import LogaSmsClient

client = LogaSmsClient()
response = client.send('+22370000000', 'Hello from Python!')
print(f"Sent: {response.externalRefNo}")

# Check delivery status
status = client.check_status(response.externalRefNo)
print(f"Status: {status.status}")
```

## Configuration

The SDK can be configured via environment variables or constructor parameters:

| Environment Variable | Constructor Parameter | Required | Default |
|---|---|---|---|
| `LOGA_SMS_CLIENT_ID` | `client_id` | For OAuth | — |
| `LOGA_SMS_CLIENT_SECRET` | `client_secret` | For OAuth | — |
| `LOGA_SMS_API_KEY` | `api_key` | Yes | — |
| `LOGA_SMS_BASE_URL` | `base_url` | No | `https://api.sms.loga-apps.com` |
| `LOGA_SMS_TOKEN_URL` | `token_url` | No | `{base_url}/oauth/v2/token` |
| `LOGA_SMS_DEFAULT_SENDER_NAME` | `default_sender_name` | No | — |
| `LOGA_SMS_DEFAULT_CALLBACK_URL` | `default_callback_url` | No | — |
| `LOGA_SMS_TIMEOUT_MS` (ms) | `timeout` (seconds) | No | `30` |
| `LOGA_SMS_CONNECT_TIMEOUT_MS` (ms) | `connect_timeout` (seconds) | No | `10` |
| `LOGA_SMS_MAX_RETRIES` | `max_retries` | No | `2` |
| _(none)_ | `session` | No | a new `requests.Session` (pass yours for proxies, retries or mTLS) |

## Usage

### Creating a Client

```python
from loga_sms_sdk import LogaSmsClient

# All values from environment variables
client = LogaSmsClient()

# Or pass explicitly (overrides environment variables)
client = LogaSmsClient(
    client_id='your-client-id',
    client_secret='your-client-secret',
    api_key='your-api-key',
    base_url='https://api.sms.loga-apps.com',
    default_sender_name='MyApp',
    default_callback_url='https://myapp.com/sms-callback',
    timeout=15,
)
```

### Sending SMS

```python
from loga_sms_sdk import LogaSmsClient, SmsPriority

client = LogaSmsClient()

# Simple send (defaults to QUEUED priority)
response = client.send('+22370000000', 'Hello!')

# With all options
response = client.send(
    '+22370000000',
    'Urgent message',
    priority=SmsPriority.INSTANT,
    sender_name='MyApp',
    callback_url='https://myapp.com/sms-callback',
    idempotency_key='my-unique-key-789',
)
```

### Checking Status

```python
# By external reference number
status = client.check_status('ext-ref-123')
print(f"Status: {status.status}")
print(f"Receiver: {status.receiverAddress}")
print(f"Created: {status.createdAt}")

# By idempotency key
status = client.check_status(idempotency_key='my-idempotency-key-456')
print(f"Status: {status.status}")
```

### Error Handling (V1)

V1 endpoints keep their 1.x behaviour: HTTP errors surface as `requests.HTTPError`.

```python
from requests.exceptions import HTTPError

try:
    response = client.send('+22370000000', 'Hello!')
except HTTPError as e:
    print(f"HTTP {e.response.status_code}: {e}")
```

## API V2

### Sending a message

```python
from loga_sms_sdk import LogaSmsClient, SendMessageRequest, SmsPriority

client = LogaSmsClient()

message = client.send_message(
    SendMessageRequest(
        receiver_address='+22370000000',
        message='Your code is 4821',
        priority=SmsPriority.TRANSACTION,
        client_reference='order-42',
        metadata={'orderId': '42'},
        callback_url='https://myapp.com/webhooks/loga',
    ),
    idempotency_key='order-42-otp',
)

print(message.message_id)   # LOGA-SMS-20261207-101530-8F2A4C7E
print(message.status)       # QUEUED
print(message.replayed)     # True when the Idempotency-Key was already used
```

`send_message` also accepts a plain dict using the API field names (`receiverAddress`, `message`, ...).
The `Idempotency-Key` is limited to 128 characters; when omitted, the SDK generates a UUID.

### Batch, lookup, search and account

```python
from datetime import datetime, timedelta, timezone

from loga_sms_sdk import BatchMessage, MessageSearch, SendMessageRequest

batch = client.send_batch([
    BatchMessage('invoice-1', SendMessageRequest('+22370000000', 'Invoice #1 is ready')),
    BatchMessage('invoice-2', SendMessageRequest('+22370000001', 'Invoice #2 is ready')),
])
for item in batch.results:
    print(item.idempotency_key, item.result.message_id if item.accepted else item.problem['code'])

message = client.get_message('LOGA-SMS-20261207-101530-8F2A4C7E')

page = client.search_messages(status='FAILED', from_=datetime.now(timezone.utc) - timedelta(days=1), size=20)
for item in page.items:
    print(item.message_id, item.error.code if item.error else None)

account = client.get_account()
print(account.rate_limits.per_minute)  # -1 = unlimited
```

Search dates must be timezone-aware; `size` is one of 5, 10, 20, 50 or 100.

### Error handling

V2 errors are RFC 9457 problem details. The SDK raises `LogaSmsApiError`, which is also a `requests.HTTPError`.

```python
import time

from loga_sms_sdk import LogaSmsApiError

try:
    client.send_message(request, idempotency_key='order-42-otp')
except LogaSmsApiError as e:
    print(e.status, e.code, e.trace_id)    # 400 INVALID_REQUEST <quote it to support>
    for error in e.errors:
        print(f"{error.field}: {error.message}")
    if e.retryable:                         # 429, 5xx or REQUEST_IN_PROGRESS
        time.sleep(e.retry_after or 1)
```

## Webhooks

Loga SMS signs every V2 callback with your API key:
`Loga-Signature: v1=hex(HMAC-SHA256(api_key, "{Loga-Timestamp}.{raw body}"))`.
Always verify the **raw** body, then deduplicate on `event_id`. Answer `2xx` quickly; `410 Gone` stops retries.

```python
import os

from fastapi import FastAPI, HTTPException, Request, Response

from loga_sms_sdk import WebhookEvent, parse_webhook_event, verify_webhook_signature

app = FastAPI()


@app.post('/webhooks/loga')
async def loga_webhook(request: Request):
    raw_body = await request.body()
    if not verify_webhook_signature(raw_body, request.headers, os.environ['LOGA_SMS_API_KEY']):
        raise HTTPException(status_code=401)

    event = parse_webhook_event(raw_body)
    if event.event_type == WebhookEvent.MESSAGE_FAILED:
        print(event.data.message_id, event.data.error.code)
    return Response(status_code=204)
```

`verify_webhook_signature` accepts any header mapping (Flask/Django/FastAPI headers, a dict, or WSGI
`HTTP_LOGA_SIGNATURE` keys). The default tolerance is 300 seconds.

## Versioning and support

| SDK line | API V1 | API V2 | Branch | Status |
|---|---|---|---|---|
| 2.x | Yes, unchanged | Yes | `main`, `2.x` | Active |
| 1.x | Yes | No | `1.x` | Maintenance (bug and security fixes) |

The SDK follows [Semantic Versioning](https://semver.org/). See [VERSIONING.md](VERSIONING.md) for the
branch model, support periods, deprecation policy and release process.

## Migrating from 1.x

| 1.x | 2.x |
|---|---|
| Token from `/oauth/v1/token` (form `clientId`/`clientSecret`) | `/oauth/v2/token` with HTTP Basic. Set `LOGA_SMS_TOKEN_URL` to the v1 URL to keep the old flow |
| `send(to, message, ...)` → `SMSSendResponse` | `send_message(SendMessageRequest, idempotency_key)` → `Message` |
| `response.externalRefNo` | `message.message_id` |
| `check_status(external_ref_no)` | `get_message(message_id)` or `search_messages(...)` |
| `SmsPriority.QUEUED` | `SmsPriority.CAMPAIGN` |
| `requests.HTTPError` | `LogaSmsApiError` (still a `requests.HTTPError`) with a stable `code` |
| Unsigned callback | Signed webhook, verify with `verify_webhook_signature` |

`send()` and `check_status()` still work unchanged against the V1 endpoints. Deploy a server exposing
`/oauth/v2/token` before upgrading, or pin `LOGA_SMS_TOKEN_URL` to `/oauth/v1/token`.

## API Reference

| Method | Parameters | Description |
|---|---|---|
| `send_message()` | `request, idempotency_key=None` | V2: send one message |
| `send_batch()` | `messages` (`BatchMessage` list) | V2: send up to 100 messages, one result per item |
| `get_message()` | `message_id` | V2: read one message |
| `search_messages()` | `search=None` or keyword criteria | V2: paginated search |
| `get_account()` | — | V2: scopes, allowed priorities, rate limits and current usage |
| `send()` | `to, message, priority, sender_name, callback_url, idempotency_key` | V1: send an SMS |
| `check_status()` | `external_ref_no, idempotency_key` | V1: check delivery status (provide at least one) |

### Models

| Class | Fields |
|---|---|
| `Message` | `message_id`, `status`, `receiver_address`, `sender_name`, `priority`, `route`, `segments`, `encoding`, `client_reference`, `metadata`, `error`, `created_at`, `updated_at`, `sent_at`, `replayed`, `is_final` |
| `MessagePage` | `items`, `page`, `size`, `total_items`, `total_pages`, `has_next` |
| `BatchSendResponse` | `accepted`, `rejected`, `results` (`BatchItemResult`) |
| `Account` | `client_id`, `application_name`, `billing`, `scopes`, `allowed_priorities`, `rate_limits`, `usage`, `has_scope()`, `allows_priority()` |
| `WebhookEvent` | `event_id`, `event_type`, `api_version`, `created_at`, `data` |
| `SMSSendResponse` | `externalRefNo`, `status`, `message` |
| `SmsStatusResponse` | `externalRefNo`, `status`, `receiverAddress`, `createdAt`, `updatedAt`, `message` |
| `SmsPriority` | Enum: `INSTANT`, `TRANSACTION`, `CAMPAIGN`, `QUEUED` (V1 alias of `CAMPAIGN`) |

## Development

```bash
pip install -e ".[dev]"
pytest
```

## Examples

See the [examples/fastapi-app/](examples/fastapi-app/) directory for a complete FastAPI integration example.
