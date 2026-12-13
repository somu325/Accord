"""httpx auth that sends a Google-signed ID token, for calling a private Cloud Run service."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import AsyncGenerator, Callable
from typing import Protocol

import google.auth.exceptions
import httpx
from google.auth.transport.requests import Request
from google.oauth2 import id_token


class IdTokenCredentials(Protocol):
    token: str | None

    @property
    def valid(self) -> bool: ...

    def refresh(self, request: Request) -> None: ...


def _metadata_credentials(audience: str) -> IdTokenCredentials:
    # On Cloud Run this resolves to the service's runtime service account via the metadata server.
    credentials: IdTokenCredentials = id_token.fetch_id_token_credentials(  # type: ignore[no-untyped-call]
        audience, Request()
    )
    return credentials


class IdTokenUnavailableError(Exception):
    pass


class GoogleIdTokenAuth(httpx.Auth):
    def __init__(
        self,
        audience: str,
        *,
        credentials_factory: Callable[[str], IdTokenCredentials] = _metadata_credentials,
    ) -> None:
        # Cloud Run only accepts the bare service URL as the audience.
        self._audience = audience.rstrip("/")
        self._credentials_factory = credentials_factory
        self._credentials: IdTokenCredentials | None = None
        self._lock = threading.Lock()

    async def async_auth_flow(
        self, request: httpx.Request
    ) -> AsyncGenerator[httpx.Request, httpx.Response]:
        try:
            token = await self._token()
        except (google.auth.exceptions.GoogleAuthError, IdTokenUnavailableError) as exc:
            raise httpx.RequestError(
                "could not obtain a Google ID token for mockbiz", request=request
            ) from exc
        request.headers["Authorization"] = f"Bearer {token}"
        yield request

    async def _token(self) -> str:
        credentials = self._credentials
        if credentials is not None and credentials.valid and credentials.token:
            return credentials.token
        # Refreshing does blocking network I/O, so keep it off the event loop.
        return await asyncio.to_thread(self._refreshed_token)

    def _refreshed_token(self) -> str:
        with self._lock:
            if self._credentials is None:
                self._credentials = self._credentials_factory(self._audience)
            if not self._credentials.valid or not self._credentials.token:
                self._credentials.refresh(Request())
            if not self._credentials.token:
                raise IdTokenUnavailableError("ID token refresh returned no token")
            return self._credentials.token
