import socket
import unittest
from unittest import mock

import requests

from loga_sms_sdk import LogaSmsClient
from loga_sms_sdk.retry import RetryPolicy, call_with_retry, is_retryable, resolve_policy
from tests.fake_transport import FakeTransport, session_with

TOKEN = {"access_token": "t", "token_type": "Bearer", "expires_in": 3600}
MESSAGE = {"messageId": "M-1", "status": "QUEUED"}


def http_error(status: int, headers=None) -> requests.HTTPError:
    response = requests.Response()
    response.status_code = status
    response.headers.update(headers or {})
    return requests.HTTPError(response=response)


class RetryTest(unittest.TestCase):
    def setUp(self) -> None:
        sleeper = mock.patch("loga_sms_sdk.retry.time.sleep")
        self.sleep = sleeper.start()
        self.addCleanup(sleeper.stop)

    def client(self, transport: FakeTransport, max_retries: int = 2) -> LogaSmsClient:
        return LogaSmsClient(client_id="c", client_secret="s", api_key="k", base_url="https://api.test",
                             session=session_with(transport), max_retries=max_retries)

    def send_keys(self, transport: FakeTransport):
        return [r.headers["Idempotency-Key"] for r in transport.requests if "Idempotency-Key" in r.headers]

    def test_send_is_replayed_on_503_with_the_same_idempotency_key(self):
        transport = FakeTransport().reply(200, TOKEN).reply(503).reply(502).reply(202, MESSAGE)
        sent = self.client(transport).send_message({"receiverAddress": "74007045", "message": "hello"})
        self.assertEqual("M-1", sent.message_id)
        keys = self.send_keys(transport)
        self.assertEqual(3, len(keys))
        self.assertEqual(1, len(set(keys)))

    def test_retries_stop_at_the_limit(self):
        transport = FakeTransport().reply(200, TOKEN).reply(503).reply(503).reply(202, MESSAGE)
        with self.assertRaises(Exception):
            self.client(transport, max_retries=1).send_message({"receiverAddress": "74007045", "message": "hello"})
        self.assertEqual(2, len(self.send_keys(transport)))

    def test_connection_refused_is_retried_then_raised(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        client = LogaSmsClient(api_key="k", base_url=f"http://127.0.0.1:{port}", max_retries=2)
        with self.assertRaises(requests.ConnectionError):
            client.get_account()
        self.assertEqual(2, self.sleep.call_count)

    def test_decisions(self):
        self.assertTrue(is_retryable(requests.exceptions.ConnectTimeout(), False))
        self.assertFalse(is_retryable(requests.exceptions.ReadTimeout(), False))
        self.assertTrue(is_retryable(requests.exceptions.ReadTimeout(), True))
        self.assertFalse(is_retryable(requests.exceptions.SSLError(), True))
        self.assertFalse(is_retryable(http_error(503), False))
        self.assertTrue(is_retryable(http_error(503), True))
        self.assertFalse(is_retryable(http_error(500), True))
        self.assertFalse(is_retryable(http_error(400), True))

    def test_delays(self):
        policy = RetryPolicy()
        self.assertEqual(2.0, policy.delay(1, http_error(503, {"Retry-After": "2"})))
        self.assertEqual(-1, policy.delay(1, http_error(503, {"Retry-After": "60"})))
        self.assertTrue(0.5 <= policy.delay(2, requests.exceptions.ConnectTimeout()) <= 1.0)

    def test_zero_disables_retrying(self):
        calls = []

        def fail():
            calls.append(1)
            raise requests.exceptions.ConnectTimeout()

        with self.assertRaises(requests.exceptions.ConnectTimeout):
            call_with_retry(fail, True, RetryPolicy(max_retries=0))
        self.assertEqual(1, len(calls))

    def test_configuration(self):
        with mock.patch.dict("os.environ", {"LOGA_SMS_MAX_RETRIES": "4"}):
            self.assertEqual(4, resolve_policy(None).max_retries)
        with mock.patch.dict("os.environ", {"LOGA_SMS_MAX_RETRIES": "x"}):
            with self.assertRaises(ValueError):
                resolve_policy(None)
        with self.assertRaises(ValueError):
            resolve_policy(-1)


if __name__ == "__main__":
    unittest.main()
