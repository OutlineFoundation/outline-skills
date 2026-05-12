#!/usr/bin/env python3
"""DigitalOcean HTTP API client service."""

import json
import urllib.error
import urllib.request

from outline_error import OutlineError
from token_manager import TokenError, TokenManager


class ApiError(OutlineError):
    """Raised when DigitalOcean API requests fail."""

    def __init__(self, message: str, status_code: int = None):
        super().__init__(message)
        self.status_code = status_code


class DigitalOceanApiClient:
    """Encapsulates DigitalOcean API communication, base URL, and error handling."""

    BASE_URL = "https://api.digitalocean.com/v2/"

    def __init__(self, token_manager: TokenManager):
        self.token_manager = token_manager

    def _make_request(
        self, path: str, method: str = "GET", data: dict = None, catch_errors: bool = False
    ) -> dict:
        try:
            token = self.token_manager.get_token()
        except TokenError:
            if catch_errors:
                return None
            raise

        url = f"{self.BASE_URL}{path.lstrip('/')}"

        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }

        req_data = None
        if data is not None:
            req_data = json.dumps(data).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(
            url, data=req_data, headers=headers, method=method
        )

        try:
            with urllib.request.urlopen(req) as response:
                body = response.read().decode("utf-8")
                if not body:
                    return {}
                return json.loads(body)
        except urllib.error.HTTPError as e:
            if catch_errors:
                return None
            body = e.read().decode("utf-8")
            raise ApiError(
                f"DigitalOcean API Error ({e.code}): {body}", status_code=e.code
            )
        except Exception as e:
            if catch_errors:
                return None
            raise ApiError(f"Request failed: {e}")

    def get(self, path: str, catch_errors: bool = False) -> dict:
        return self._make_request(path, method="GET", catch_errors=catch_errors)

    def post(self, path: str, data: dict, catch_errors: bool = False) -> dict:
        return self._make_request(
            path, method="POST", data=data, catch_errors=catch_errors
        )

    def delete(self, path: str, catch_errors: bool = False) -> dict:
        return self._make_request(path, method="DELETE", catch_errors=catch_errors)
