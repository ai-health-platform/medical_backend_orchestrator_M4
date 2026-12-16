"""Clients HTTP pour M1 et M2."""

import time
import requests
from django.conf import settings

from orchestrator.errors import make_api_error
from orchestrator.validators import validate_service_response


def call_service(
    service,
    endpoint,
    payload,
    request_id,
    timeout,
    idempotent=False,
):
    if service == "M1":
        base_url = settings.M1_BASE_URL
        token = settings.M1_INTERNAL_TOKEN
    elif service == "M2":
        base_url = settings.M2_BASE_URL
        token = settings.M2_INTERNAL_TOKEN
    else:
        raise make_api_error("INTERNAL_ERROR", request_id=request_id)

    url = f"{base_url.rstrip('/')}/{endpoint.lstrip('/')}"
    headers = {
        "Content-Type": "application/json",
        "X-Request-ID": request_id,
        "X-Internal-Token": token,
    }

    # Retry uniquement si la route est idempotente.
    attempts = 2 if idempotent else 1

    deadline = time.monotonic() + 28
    for attempt in range(attempts):
        if attempt:
            timeout = min(timeout, max(0.1, deadline - time.monotonic()))
        try:
            response = requests.post(
                url,
                json=payload,
                headers=headers,
                timeout=timeout,
                allow_redirects=False,
            )

        except requests.Timeout:
            if attempt + 1 < attempts:
                continue
            raise make_api_error(
                "SERVICE_TIMEOUT",
                request_id=request_id,
                retryable=idempotent,
            ) from None

        except requests.RequestException:
            if attempt + 1 < attempts:
                continue
            raise make_api_error(
                "SERVICE_UNAVAILABLE",
                request_id=request_id,
                retryable=idempotent,
            ) from None

        if response.status_code >= 500:
            if attempt + 1 < attempts:
                continue
            raise make_api_error(
                "SERVICE_UNAVAILABLE",
                request_id=request_id,
                retryable=idempotent,
            )

        if response.status_code == 401:
            raise make_api_error("UNAUTHORIZED", request_id=request_id)

        if response.status_code == 409:
            raise make_api_error("BUSINESS_ERROR", request_id=request_id)

        if response.status_code == 400:
            details = {}
            if service == "M2" and endpoint == "/v1/diagnosis/steps":
                try:
                    if response.json()["error"]["details"]["reason"] == "INVALID_STATE":
                        details["reason"] = "INVALID_STATE"
                except (KeyError, TypeError, ValueError):
                    pass
            raise make_api_error("INVALID_REQUEST", request_id=request_id, details=details)
        if response.status_code != 200:
            raise make_api_error("INVALID_SERVICE_RESPONSE", request_id=request_id)

        try:
            data = response.json()
        except ValueError:
            raise make_api_error(
                "INVALID_SERVICE_RESPONSE",
                request_id=request_id,
            ) from None

        return validate_service_response(
            data,
            request_id=request_id,
            service=service,
            endpoint=endpoint,
        )

    raise make_api_error(
        "SERVICE_UNAVAILABLE",
        request_id=request_id,
        retryable=idempotent,
    )
