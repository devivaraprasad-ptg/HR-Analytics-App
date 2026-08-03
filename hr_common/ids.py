from __future__ import annotations

import re
from typing import Any

HR_PREFIX = "HR-"
KRONOS_SEQ_PATTERN = re.compile(r"^KRN-(\d{8})$")
ADP_SEQ_PATTERN = re.compile(r"^ADP-(\d{8})$")
WRONG_ID_PATTERN = re.compile(r"^(KRN|ADP)-WRONG-")


def strip_hr_prefix(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    if text == "nan" or text == "":
        return None
    return text[len(HR_PREFIX):] if text.startswith(HR_PREFIX) else text


def apply_hr_prefix(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    if text == "nan" or text == "":
        return None
    return text if text.startswith(HR_PREFIX) else f"{HR_PREFIX}{text}"


def kronos_ordinal(kronos_id: Any) -> int | None:
    """Decode the 0-based generation ordinal from a well-formed ``KRN-{i:08d}`` id.

    Returns ``None`` for WRONG/garbage ids (they encode no ordinal and are therefore
    unresolvable). The generator emits one id per employee in ``employment_id`` order,
    so this ordinal equals the employee's rank in that order.
    """
    if kronos_id is None:
        return None
    match = KRONOS_SEQ_PATTERN.match(str(kronos_id))
    return int(match.group(1)) if match else None


def adp_ordinal(adp_id: Any) -> int | None:
    """Decode the 0-based generation ordinal from a well-formed ``ADP-{i:08d}`` id.

    See :func:`kronos_ordinal`; returns ``None`` for WRONG/garbage ids.
    """
    if adp_id is None:
        return None
    match = ADP_SEQ_PATTERN.match(str(adp_id))
    return int(match.group(1)) if match else None


def is_wrong_source_id(source_id: str) -> bool:
    return bool(WRONG_ID_PATTERN.match(source_id))
