"""Domain checks for new accounts. A usable mail route is not proof of ownership."""

import logging
from functools import lru_cache

import dns.exception
from disposable_email_domains import blocklist
from email_validator import (
    EmailNotValidError,
    EmailUndeliverableError,
    caching_resolver,
    validate_email,
)
from fastapi import HTTPException

from app.core.config import settings


@lru_cache(maxsize=1)
def resolver():
    return caching_resolver(timeout=3)


def disposable(domain):
    labels = domain.lower().split(".")
    return any(".".join(labels[i:]) in blocklist for i in range(len(labels) - 1))


def check_registration(email):
    try:
        parsed = validate_email(email, allow_smtputf8=False, check_deliverability=False)
    except EmailNotValidError:
        raise HTTPException(422, "Check the email address and domain spelling.") from None
    domain = parsed.ascii_domain
    if disposable(domain):
        raise HTTPException(422, "Use a permanent email address so you can recover your account.")
    # Offline QA must keep working without DNS, including example.com fixtures.
    if settings.AUTH_MAIL_MODE == "smtp":
        check_route(email)


def check_route(email):
    domain = email.rsplit("@", 1)[1]
    if domain in {"example.com", "example.net", "example.org"}:
        raise HTTPException(422, "This is a test address. Use a real inbox or switch to local testing.")
    try:
        result = validate_email(
            email, allow_smtputf8=False, check_deliverability=True, dns_resolver=resolver()
        )
    except EmailUndeliverableError:
        raise HTTPException(
            422, "This domain has no usable mail server. Check the spelling or use another address."
        ) from None
    except EmailNotValidError:
        raise HTTPException(422, "Check the email address and domain spelling.") from None
    except (dns.exception.DNSException, OSError):
        result = None
    if not getattr(result, "mx", None):
        # An unavailable local resolver says nothing about the SMTP relay's route.
        # Registration remains pending until the recipient supplies email proof.
        logging.getLogger(__name__).warning(
            "Mail DNS check inconclusive. Deferring delivery to SMTP. Email verification is still required."
        )
