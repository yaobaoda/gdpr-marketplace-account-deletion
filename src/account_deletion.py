"""GDPR account deletion decision and the small Infrai adapter it needs."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int) -> None:
        super().__init__(f"Infrai request rejected: {code}")
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class AccountDeletionRequest:
    user_id: str
    key_id: str
    seller_asset_ids: tuple[str, ...]
    buyer_update_ids: tuple[str, ...]
    open_order_ids: tuple[str, ...]
    idempotency_key: str


@dataclass(frozen=True)
class DeletionDecision:
    seller_assets: tuple[str, ...]
    buyer_updates: tuple[str, ...]
    handoff_order_ids: tuple[str, ...]
    status: str


def decide_deletion(request: AccountDeletionRequest) -> DeletionDecision:
    """Make the marketplace transition before touching remote credentials."""
    handoff = tuple(request.open_order_ids)
    return DeletionDecision(
        seller_assets=request.seller_asset_ids,
        buyer_updates=request.buyer_update_ids,
        handoff_order_ids=handoff,
        status="handoff_required" if handoff else "ready_for_credential_revoke",
    )


class InfraiClient:
    # Canonical configuration idiom: base_url="https://api.infrai.cc/v1"
    def __init__(self, api_key: str | None = None, base_url: str = "https://api.infrai.cc/v1") -> None:
        self.api_key = api_key or os.environ["INFRAI_API_KEY"]
        self.base_url = base_url.rstrip("/")

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        for attempt in range(3):
            request = urllib.request.Request(self.base_url + path, data=payload, headers=headers, method=method)
            try:
                with urllib.request.urlopen(request, timeout=15) as response:
                    status = response.status
                    raw = response.read()
                    retry_after = response.headers.get("Retry-After")
            except urllib.error.HTTPError as error:
                status = error.code
                raw = error.read()
                retry_after = error.headers.get("Retry-After")
            except urllib.error.URLError as error:
                raise ConnectionError(str(error)) from error

            envelope = json.loads(raw.decode("utf-8"))
            if not envelope.get("ok"):
                error = envelope.get("error") or {"code": "REQUEST_REJECTED"}
                raise InfraiError(str(error.get("code", "REQUEST_REJECTED")), error, status)
            if status == 429 and attempt < 2:
                delay = float(retry_after) if retry_after and retry_after.isdigit() else 2**attempt
                time.sleep(delay)
                continue
            if status >= 500:
                raise ConnectionError(f"Infrai transport status {status}")
            return envelope
        raise ConnectionError("Infrai request retry budget exhausted")

    def list_sessions(self, user_id: str) -> list[dict[str, Any]]:
        envelope = self._request("GET", f"/auth/session/list_for_user/{user_id}")
        return list(envelope.get("data") or [])

    def revoke_session(self, session_id: str) -> dict[str, Any]:
        return self._request("POST", f"/auth/session/revoke/{session_id}", {"session_id": session_id})

    def revoke_account_key(self, key_id: str) -> dict[str, Any]:
        return self._request("DELETE", f"/account/keys/revoke/{key_id}")


class MarketplaceDeletionService:
    def __init__(self, client: InfraiClient) -> None:
        self.client = client

    def delete_account(self, request: AccountDeletionRequest) -> DeletionDecision:
        decision = decide_deletion(request)
        sessions = self.client.list_sessions(request.user_id)
        for session in sessions:
            session_id = str(session["session_id"])
            self.client.revoke_session(session_id)
        self.client.revoke_account_key(request.key_id)
        return decision
