import json
from typing import Any, Dict, List, Optional

import requests
from requests.adapters import BaseAdapter


class FakeTransport(BaseAdapter):
    def __init__(self) -> None:
        super().__init__()
        self.responses: List[requests.Response] = []
        self.requests: List[requests.PreparedRequest] = []
        self.timeouts: List[Any] = []

    def reply(self, status: int, body: Any = None, headers: Optional[Dict[str, str]] = None) -> "FakeTransport":
        response = requests.Response()
        response.status_code = status
        response.headers.update(headers or {})
        response._content = json.dumps(body).encode() if body is not None else b""
        self.responses.append(response)
        return self

    def send(self, request, **kwargs):
        self.requests.append(request)
        self.timeouts.append(kwargs.get("timeout"))
        response = self.responses.pop(0)
        response.request = request
        response.url = request.url
        return response

    def close(self) -> None:
        pass


def session_with(transport: FakeTransport) -> requests.Session:
    session = requests.Session()
    session.mount("https://", transport)
    return session
