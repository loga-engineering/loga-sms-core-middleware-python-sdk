from typing import Any, Dict, List, Optional

import requests

from .models.v2 import FieldError


class LogaSmsError(Exception):
    pass


class LogaSmsApiError(LogaSmsError, requests.HTTPError):
    def __init__(self, problem: Dict[str, Any], response: Optional[requests.Response] = None,
                 retry_after: Optional[int] = None):
        self.problem = problem
        self.status: int = int(problem.get("status") or 0)
        self.code: str = str(problem.get("code") or "")
        self.title: Optional[str] = problem.get("title")
        self.detail: Optional[str] = problem.get("detail")
        self.trace_id: Optional[str] = problem.get("traceId")
        self.errors: List[FieldError] = [FieldError.from_dict(e) for e in problem.get("errors") or []]
        self.retry_after = retry_after
        reason = self.detail or self.title
        super().__init__(f"HTTP {self.status} {self.code}" + (f": {reason}" if reason else ""), response=response)

    @property
    def retryable(self) -> bool:
        return self.status == 429 or self.status >= 500 or self.code == "REQUEST_IN_PROGRESS"

    @staticmethod
    def is_problem(body: Any) -> bool:
        return isinstance(body, dict) and isinstance(body.get("code"), str) and isinstance(body.get("status"), int)
