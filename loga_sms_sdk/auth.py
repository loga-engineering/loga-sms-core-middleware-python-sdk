import base64
import time
from typing import Optional, Tuple, Union
from urllib.parse import quote

import requests

from .errors import LogaSmsError
from .retry import RetryPolicy, call_with_retry

LEGACY_TOKEN_PATH = "/oauth/v1/token"
EXPIRY_MARGIN_SECONDS = 60


class TokenManager:
    def __init__(self, session: requests.Session, token_url: str, client_id: str, client_secret: str, timeout: Union[float, Tuple[float, float]],
                 retry_policy: Optional[RetryPolicy] = None):
        self._session = session
        self._token_url = token_url
        self._client_id = client_id
        self._client_secret = client_secret
        self._timeout = timeout
        self._retry_policy = retry_policy or RetryPolicy(max_retries=0)
        self._access_token: Optional[str] = None
        self._expires_at = 0.0

    def get_access_token(self) -> str:
        now = time.time()
        if self._access_token and now < self._expires_at - EXPIRY_MARGIN_SECONDS:
            return self._access_token

        data = {"grant_type": "client_credentials"}
        headers = {}
        if self._token_url.rstrip().endswith(LEGACY_TOKEN_PATH):
            data.update(clientId=self._client_id, clientSecret=self._client_secret)
        else:
            credentials = f"{quote(self._client_id, safe='')}:{quote(self._client_secret, safe='')}"
            headers["Authorization"] = "Basic " + base64.b64encode(credentials.encode()).decode()

        def send() -> requests.Response:
            response = self._session.post(self._token_url, data=data, headers=headers, timeout=self._timeout)
            response.raise_for_status()
            return response

        response = call_with_retry(send, True, self._retry_policy)
        body = response.json()
        if not body.get("access_token"):
            raise LogaSmsError("Token endpoint returned no access_token")

        self._access_token = body["access_token"]
        self._expires_at = now + int(body.get("expires_in") or 0)
        return self._access_token

    def invalidate(self) -> None:
        self._access_token = None
        self._expires_at = 0.0
