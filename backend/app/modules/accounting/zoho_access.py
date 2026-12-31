"""Operator-managed Zoho India routes and in-memory OAuth token renewal."""
from functools import lru_cache
from threading import Lock
from time import monotonic
from typing import Annotated

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr, TypeAdapter, ValidationError

from app.core.config import settings
from app.modules.organizations.models import MembershipRole

TOKEN_URL = "https://accounts.zoho.in/oauth/v2/token"
ProviderID = Annotated[str, Field(pattern=r"^[0-9]{1,35}$")]
LocalID = Annotated[int, Field(strict=True, gt=0, lt=2**63)]


class Route(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    workspace_id: LocalID
    account_id: LocalID
    organization_id: ProviderID
    bank_id: ProviderID
    access_token: SecretStr | None = None
    refresh_token: SecretStr | None = None


_routes = TypeAdapter(Annotated[list[Route], Field(max_length=64)])


def usable(secret):
    if secret is None:
        return False
    value = secret.get_secret_value()
    return bool(value) and value.isascii() and value.isprintable() and not any(c.isspace() for c in value)


def destinations(member):
    """Return only this owner's routes. A malformed list must never fall back to a different account."""
    if member.role != MembershipRole.OWNER:
        return "owner_only", {}
    try:
        if settings.ZOHO_CONNECTIONS is not None:
            routes = _routes.validate_json(settings.ZOHO_CONNECTIONS.get_secret_value())
        elif settings.ZOHO_ACCESS_TOKEN:
            routes = [Route(workspace_id=settings.ZOHO_WORKSPACE_ID, account_id=settings.ZOHO_ACCOUNT_ID,
                            organization_id=settings.ZOHO_ORGANIZATION_ID, bank_id=settings.ZOHO_BANK_ID,
                            access_token=settings.ZOHO_ACCESS_TOKEN)]
        else:
            routes = []
    except ValidationError:
        return "invalid", {}
    seen_banks, seen_accounts = set(), set()
    selected = {}
    for route in routes:
        bank = route.organization_id, route.bank_id
        if (bank in seen_banks or route.account_id in seen_accounts or
                (route.access_token is None) == (route.refresh_token is None) or
                not usable(route.access_token or route.refresh_token) or
                (route.refresh_token and not (usable(settings.ZOHO_CLIENT_ID) and usable(settings.ZOHO_CLIENT_SECRET)))):
            return "invalid", {}
        seen_banks.add(bank)
        seen_accounts.add(route.account_id)
        if route.workspace_id == member.organization_id:
            selected[route.account_id] = route
    return ("configured" if selected else "disabled"), selected


def timeout(deadline):
    left = deadline - monotonic()
    if left <= 0:
        raise HTTPException(504, "Zoho took too long. Try a shorter period.")
    return min(left, 6)


class TokenSlot:
    def __init__(self):
        self.lock = Lock()
        self.token = None
        self.expires = self.retry_at = 0

    def get(self, client, refresh, deadline, rejected):
        if not self.lock.acquire(timeout=timeout(deadline)):
            raise HTTPException(504, "Zoho renewal is busy. Preview again shortly.")
        try:
            now = monotonic()
            if self.token and self.token != rejected and now < self.expires:
                return self.token
            if now < self.retry_at:
                raise HTTPException(503, "Zoho renewal paused. Check read access and try again later.")
            self.token = None
            self.retry_at = now + 60
            response = client.post(TOKEN_URL, data={
                "grant_type": "refresh_token",
                "client_id": settings.ZOHO_CLIENT_ID.get_secret_value(),
                "client_secret": settings.ZOHO_CLIENT_SECRET.get_secret_value(),
                "refresh_token": refresh.get_secret_value(),
            }, timeout=timeout(deadline))
            if response.status_code == 429:
                self.retry_at = now + 600
                raise HTTPException(429, "Zoho renewal limit reached. Try again later.")
            if response.status_code != 200:
                raise ValueError
            data = response.json()
            value, lifetime = data["access_token"], data["expires_in"]
            if ("error" in data or not isinstance(value, str) or not usable(SecretStr(value))
                    or type(lifetime) is not int or lifetime <= 0):
                raise ValueError
            self.expires = now + min(lifetime, 3600) - min(60, lifetime / 2)
            self.token = SecretStr(value)
            self.retry_at = now + 60 if rejected else 0
            return self.token
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise HTTPException(503, "Zoho renewal failed. Ask the operator to check read access.") from None
        finally:
            self.lock.release()


@lru_cache(maxsize=64)
def _slot(client_id, client_secret, refresh):
    # Accounts that share a grant also share one refresh lock and expiry.
    return TokenSlot()


def access(client, route, deadline, rejected=None):
    if route.access_token:
        return route.access_token
    return _slot(settings.ZOHO_CLIENT_ID, settings.ZOHO_CLIENT_SECRET, route.refresh_token).get(
        client, route.refresh_token, deadline, rejected)
