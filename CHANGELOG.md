# Changelog

## [2.0.0] - Unreleased
### Added
- Automatic retries (default 2) with exponential backoff and jitter: connection refused or unreachable is always retried; HTTP 502/503/504, timeouts and resets only for requests safe to replay (GET, token, send with an Idempotency-Key, keyed batch). `Retry-After` is honoured up to 10 s; `max_retries` option and `LOGA_SMS_MAX_RETRIES` (0 disables)
- `connect_timeout` option and `LOGA_SMS_TIMEOUT_MS` / `LOGA_SMS_CONNECT_TIMEOUT_MS` environment variables
- `Account.allowed_priorities` and `Account.allows_priority()`
- API V2 client methods: `send_message`, `send_batch`, `get_message`, `search_messages`, `get_account`
- V2 dataclasses in `loga_sms_sdk.models.v2` (`Message`, `SendMessageRequest`, `BatchMessage`, `MessageSearch`, `MessagePage`, `BatchSendResponse`, `Account`, `WebhookEvent`)
- `LogaSmsApiError` for RFC 9457 problem details (code, field errors, trace id, `Retry-After`, `retryable`); it subclasses `requests.HTTPError`
- `verify_webhook_signature`, `sign_webhook_payload` and `parse_webhook_event`
- `token_url` / `LOGA_SMS_TOKEN_URL` and `session` injection
- pytest suite (`pip install -e ".[dev]"`)

### Changed
- **BREAKING** Default token endpoint is now `/oauth/v2/token` with HTTP Basic client authentication; a URL ending in `/oauth/v1/token` keeps the legacy form flow
- The bearer token is sent per request instead of being stored on the shared session headers
- The 401 retry now only happens when OAuth credentials are configured
- The internal `access_token` / `token_expires_at` attributes moved to a private token manager

### Fixed
- V1 responses with additional fields no longer raise `TypeError`

## [1.0.0] - 2026-06-30
### Added
- Initial release
- OAuth2 client credentials authentication with automatic token refresh
- SMS sending with Instant, Transaction, Campaign, Queued priorities
- Delivery status checking
- Idempotency-Key header support
- Environment variable and constructor configuration
- Type-annotated models
