import re


def normalize_bd_phone(raw: str) -> str | None:
    """Normalize Bangladeshi phone numbers to E.164 (+8801XXXXXXXXX).

    Accepts formats like:
      +8801716252221, 8801716252221, 01716252221, 01716-252221, +880 1716-252221
    """
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("880") and len(digits) == 13 and digits[3] == "1":
        return f"+{digits}"
    if digits.startswith("01") and len(digits) == 11:
        return f"+88{digits}"
    if digits.startswith("1") and len(digits) == 10:
        return f"+880{digits}"
    return None


def mask_phone(phone_e164: str) -> str:
    if len(phone_e164) >= 8:
        return f"{phone_e164[:6]}****{phone_e164[-2:]}"
    return "****"
