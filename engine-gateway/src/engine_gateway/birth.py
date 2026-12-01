"""Validation helpers and the canonical birth context.

All calendar/time resolution is delegated to the frozen ``time_engine``
package (TimeResolver).  This module only shapes and validates transport
payloads; it never re-implements calendar logic.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from .errors import ApiError

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_SUPPORTED_SYSTEMS = ("bazi", "ziwei", "heluo")
_ALLOWED_GENDERS = ("male", "female")
_ACCURACY = ("exact", "approx", "unknown")
_MAX_YEAR = 2100
_MIN_YEAR = 1900


@dataclass(frozen=True)
class BirthRequest:
    birth_date: date
    hour: int
    minute: int | None
    timezone: str | None
    location: str
    label: str
    gender: str
    time_accuracy: str
    calendar: str
    warnings: tuple[str, ...]


def _require_object(value: Any, field: str) -> dict:
    if not isinstance(value, dict):
        raise ApiError("invalid_body", f"{field} must be an object", field=field)
    return value


def _require_str(obj: dict, key: str, field: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ApiError("missing_field", f"{field} is required", field=field)
    return value.strip()


def parse_birth(payload: Any) -> BirthRequest:
    body = _require_object(payload, "body")
    birth = _require_object(body.get("birth"), "birth")
    warnings: list[str] = []

    raw_date = _require_str(birth, "date", "birth.date")
    if not _DATE_RE.match(raw_date):
        raise ApiError("invalid_date", "birth.date must be YYYY-MM-DD", field="birth.date")
    try:
        parsed_date = date.fromisoformat(raw_date)
    except ValueError as exc:
        raise ApiError("invalid_date", "birth.date is not a real calendar date", field="birth.date") from exc
    if not (_MIN_YEAR <= parsed_date.year <= _MAX_YEAR):
        raise ApiError(
            "date_out_of_range",
            f"birth.date must be within {_MIN_YEAR}-{_MAX_YEAR}",
            field="birth.date",
        )

    accuracy = birth.get("time_accuracy", "exact")
    if accuracy not in _ACCURACY:
        raise ApiError(
            "invalid_time_accuracy",
            f"birth.time_accuracy must be one of {list(_ACCURACY)}",
            field="birth.time_accuracy",
        )

    raw_time = birth.get("time")
    hour = 12
    minute: int | None = 0
    if accuracy == "unknown":
        raw_time = None
        warnings.append("birth time not provided — noon (12:00) assumed; hour pillar is unreliable")
    if raw_time is not None:
        if not isinstance(raw_time, str) or not _TIME_RE.match(raw_time.strip()):
            raise ApiError("invalid_time", "birth.time must be HH:MM (24h)", field="birth.time")
        hour = int(raw_time[:2])
        minute = int(raw_time[3:5])
    else:
        hour, minute = 12, 0

    calendar = birth.get("calendar", "solar")
    if calendar != "solar":
        raise ApiError(
            "unsupported_calendar",
            "only the Gregorian (solar) calendar is admitted in v0",
            field="birth.calendar",
        )

    gender = body.get("gender")
    if gender not in _ALLOWED_GENDERS:
        raise ApiError(
            "invalid_gender",
            "gender must be 'male' or 'female' (no default)",
            field="gender",
        )

    latitude = birth.get("latitude")
    longitude = birth.get("longitude")
    # `place` is the legacy input name; `location` and `label` are accepted so
    # the published contract and older clients keep working.
    label = birth.get("label") or birth.get("place") or birth.get("location")
    if latitude is not None or longitude is not None:
        if not isinstance(latitude, (int, float)) or not isinstance(longitude, (int, float)):
            raise ApiError("invalid_location", "latitude/longitude must be numbers", field="birth.latitude")
        if not (-90 <= latitude <= 90) or not (-180 <= longitude <= 180):
            raise ApiError("invalid_location", "latitude/longitude out of range", field="birth.latitude")
        location = f"{float(longitude):.4f},{float(latitude):.4f}"
        label = str(label or location)
    else:
        if not isinstance(label, str) or not label.strip():
            raise ApiError(
                "missing_field",
                "birth.location (registry city) or birth.latitude/longitude is required",
                field="birth.location",
            )
        location = label.strip()
        # "London, United Kingdom" -> registry alias "London"; also handles
        # the full-width comma common in Chinese input.
        for sep in ("，", ","):
            if sep in location:
                location = location.split(sep)[0].strip()
                break

    timezone = birth.get("timezone")
    if timezone is not None and not isinstance(timezone, str):
        raise ApiError("invalid_timezone", "birth.timezone must be an IANA name", field="birth.timezone")

    return BirthRequest(
        birth_date=parsed_date,
        hour=hour,
        minute=minute,
        timezone=timezone,
        location=location,
        label=label.strip() if isinstance(label, str) else location,
        gender=gender,
        time_accuracy=accuracy,
        calendar=calendar,
        warnings=tuple(warnings),
    )


def parse_systems(payload: Any) -> tuple[str, ...]:
    if payload is None:
        return _SUPPORTED_SYSTEMS
    if not isinstance(payload, list) or not payload:
        raise ApiError("invalid_systems", "systems must be a non-empty array", field="systems")
    unknown = [s for s in payload if s not in _SUPPORTED_SYSTEMS]
    if unknown:
        raise ApiError(
            "invalid_systems",
            f"unsupported systems: {unknown}; admitted: {list(_SUPPORTED_SYSTEMS)}",
            field="systems",
        )
    return tuple(dict.fromkeys(payload))


def parse_year(payload: dict) -> int:
    year = payload.get("year")
    if year is None:
        return date.today().year
    if not isinstance(year, int) or isinstance(year, bool):
        raise ApiError("invalid_year", "year must be an integer", field="year")
    if not (_MIN_YEAR <= year <= _MAX_YEAR):
        raise ApiError("year_out_of_range", f"year must be within {_MIN_YEAR}-{_MAX_YEAR}", field="year")
    return year
