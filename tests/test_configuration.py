import pytest

from loga_sms_sdk import LogaSmsClient
from loga_sms_sdk.models.v2 import Account
from tests.fake_transport import FakeTransport, session_with


def make_client(transport=None, **options):
    transport = transport or FakeTransport()
    return LogaSmsClient(client_id="my client", client_secret="s:cret", api_key="api-key",
                         base_url="https://api.test", session=session_with(transport), **options)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.delenv("LOGA_SMS_TIMEOUT_MS", raising=False)
    monkeypatch.delenv("LOGA_SMS_CONNECT_TIMEOUT_MS", raising=False)


def test_default_timeouts():
    client = make_client()
    assert client.timeout == 30.0
    assert client.connect_timeout == 10.0


def test_timeouts_are_read_from_the_environment_in_milliseconds(monkeypatch):
    monkeypatch.setenv("LOGA_SMS_TIMEOUT_MS", "45000")
    monkeypatch.setenv("LOGA_SMS_CONNECT_TIMEOUT_MS", "2500")
    transport = FakeTransport().reply(200, {"access_token": "t", "token_type": "Bearer", "expires_in": 3600}) \
        .reply(200, {"clientId": "client-1"})

    make_client(transport).get_account()

    assert transport.timeouts == [(2.5, 45.0), (2.5, 45.0)]


def test_explicit_options_override_the_environment(monkeypatch):
    monkeypatch.setenv("LOGA_SMS_TIMEOUT_MS", "45000")
    client = make_client(timeout=5, connect_timeout=1.5)
    assert client.timeout == 5.0
    assert client.connect_timeout == 1.5


def test_invalid_environment_timeout_is_rejected(monkeypatch):
    monkeypatch.setenv("LOGA_SMS_TIMEOUT_MS", "30s")
    with pytest.raises(ValueError):
        make_client()


def test_account_exposes_allowed_priorities():
    account = Account.from_dict({"clientId": "client-1", "allowedPriorities": ["TRANSACTION", "CAMPAIGN"]})
    assert account.allowed_priorities == ["TRANSACTION", "CAMPAIGN"]
    assert account.allows_priority("queued")
    assert not account.allows_priority("INSTANT")
