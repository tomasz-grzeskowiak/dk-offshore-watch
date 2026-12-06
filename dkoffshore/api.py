"""A small, polite HTTP client for the free public APIs this project uses.

Open-Meteo, EMODnet and Energi Data Service are free services. If we ask too often
they answer HTTP 429 (too many requests); then we wait and try again instead of
hammering them. Server errors (5xx) and network errors are retried the same way.
Any other error (a wrong parameter, a missing dataset) fails at once.
"""

from __future__ import annotations

import re
import time
from typing import Any, Callable

import requests


class ApiError(RuntimeError):
    """The service did not return a usable answer after all attempts."""


def _retry_after(resp: requests.Response) -> float | None:
    """Seconds the server asks us to wait, from the header or the message text."""
    header = resp.headers.get("Retry-After")
    if header and header.strip().isdigit():
        return float(header)
    match = re.search(r"(\d+)\s*second", resp.text or "")
    return float(match.group(1)) if match else None


def fetch(
    url: str,
    params: dict[str, Any] | None = None,
    *,
    session: requests.Session | None = None,
    max_attempts: int = 5,
    pause: float = 0.5,
    timeout: float = 120,
    sleep: Callable[[float], None] = time.sleep,
    log: Callable[[str], None] = lambda msg: print(msg, flush=True),
) -> requests.Response:
    """GET `url` and return the successful response, retrying on 429, 5xx and network errors."""
    http = session or requests.Session()
    for attempt in range(1, max_attempts + 1):
        try:
            resp = http.get(url, params=params, timeout=timeout)
        except requests.RequestException as exc:
            if attempt == max_attempts:
                raise ApiError(f"{url}: {exc}") from exc
            log(f"  {url}: {type(exc).__name__}, retrying in {2 ** attempt}s")
            sleep(2 ** attempt)
            continue

        if resp.status_code == 200:
            if pause:
                sleep(pause)  # be nice to a free service
            return resp

        if resp.status_code == 429 or resp.status_code >= 500:
            if attempt == max_attempts:
                break
            wait = _retry_after(resp) or 2 ** attempt
            log(f"  {url}: HTTP {resp.status_code}, waiting {wait:.0f}s (attempt {attempt}/{max_attempts})")
            sleep(wait)
            continue

        raise ApiError(f"{url}: HTTP {resp.status_code}: {resp.text[:300]}")

    raise ApiError(f"{url}: no answer after {max_attempts} attempts")


def get_json(url: str, params: dict[str, Any] | None = None, **kwargs: Any) -> Any:
    """GET `url` and decode the JSON answer."""
    return fetch(url, params, **kwargs).json()
