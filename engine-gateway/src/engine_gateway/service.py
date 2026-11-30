"""Compute orchestration: one birth payload -> normalized system results."""

from __future__ import annotations

import datetime as _dt

from .adapters import (
    canonical_from_ctx,
    compute_bazi,
    compute_heluo,
    compute_ziwei,
    resolve_context,
)
from .birth import BirthRequest, parse_birth, parse_systems, parse_year
from .errors import ApiError


def _meta(engine: str, version: str | None, extra: dict | None = None) -> dict:
    payload = {"availability": "AVAILABLE", "engine": engine, "engine_version": version}
    if extra:
        payload.update(extra)
    return payload


def compute(payload: dict) -> dict:
    birth: BirthRequest = parse_birth(payload)
    systems = parse_systems(payload.get("systems"))
    year = parse_year(payload)

    try:
        ctx = resolve_context(birth)
    except ApiError:
        raise
    except Exception as exc:  # engine-level input rejection
        code = type(exc).__name__
        message = str(exc) or "birth context could not be resolved"
        if "location" in code.lower() or "Location" in code:
            raise ApiError("unknown_location", message, field="birth.location") from exc
        if "timezone" in code.lower() or "Timezone" in code:
            raise ApiError("invalid_timezone", message, field="birth.timezone") from exc
        raise ApiError("invalid_birth", f"{code}: {message}") from exc

    canonical = canonical_from_ctx(ctx)
    canonical.update(
        {
            "calendar": birth.calendar,
            "gender": birth.gender,
            "time_accuracy": birth.time_accuracy,
            "location": {"label": birth.label, "id": ctx.location_id, "latitude": ctx.latitude, "longitude": ctx.longitude},
            "warnings": canonical["warnings"] + list(birth.warnings),
        }
    )

    bazi_result = compute_bazi(ctx, birth)

    out: dict = {
        "canonical_input": canonical,
        "systems": {},
        "provenance": {
            "gateway_version": "0.1.0",
            "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
            "resolver_version": canonical["resolver_version"],
            "policy_version": canonical["policy_version"],
        },
    }

    if "bazi" in systems:
        out["systems"]["bazi"] = _meta(
            "bazi_paipan",
            bazi_result.get("engine_version"),
            {"calculation_version": bazi_result.get("calculation_version"), "result": bazi_result},
        )

    if "ziwei" in systems:
        try:
            ziwei_result = compute_ziwei(ctx, birth)
            out["systems"]["ziwei"] = _meta("ziwei", ziwei_result.get("engine_version"), {"result": ziwei_result})
        except Exception as exc:
            out["systems"]["ziwei"] = {
                "availability": "UNAVAILABLE",
                "engine": "ziwei",
                "reason": f"{type(exc).__name__}: {exc}",
            }

    if "heluo" in systems:
        try:
            heluo_result = compute_heluo(bazi_result, canonical, birth, year)
            out["systems"]["heluo"] = _meta("heluo", "heluo-v1", {"result": heluo_result})
        except Exception as exc:
            out["systems"]["heluo"] = {
                "availability": "UNAVAILABLE",
                "engine": "heluo",
                "reason": f"{type(exc).__name__}: {exc}",
            }

    return out
