"""Field validators shared by registration, the profile page and the vet
application. Each returns the cleaned value (or raises ValidationError),
so serializers can use them straight from a validate_<field> method."""

import re
from decimal import Decimal

from rest_framework import serializers

NAME_PUNCTUATION = " .'-"
DISPLAY_NAME_PUNCTUATION = " .'-&"


def _collapse_spaces(value):
    return re.sub(r"\s+", " ", value or "").strip()


def clean_person_name(value, max_length=150):
    """A real person's name: letters (any script, so Urdu works), spaces and
    . ' - only, at least two letters. Stops "12345", "   " or "@@@"."""
    name = _collapse_spaces(value)
    if sum(c.isalpha() for c in name) < 2:
        raise serializers.ValidationError("Enter your name (at least 2 letters).")
    if len(name) > max_length:
        raise serializers.ValidationError(f"Name must be {max_length} characters or less.")
    if any(not (c.isalpha() or c in NAME_PUNCTUATION) for c in name):
        raise serializers.ValidationError("Name can only contain letters, spaces, dots, hyphens and apostrophes.")
    return name


def clean_display_name(value):
    """The public name. Optional, and it may be a farm name, so digits and
    "&" are fine, but it still needs real letters in it."""
    name = _collapse_spaces(value)
    if not name:
        return ""
    if sum(c.isalpha() for c in name) < 2:
        raise serializers.ValidationError("Display name needs at least 2 letters.")
    if len(name) > 60:
        raise serializers.ValidationError("Display name must be 60 characters or less.")
    if any(not (c.isalnum() or c in DISPLAY_NAME_PUNCTUATION) for c in name):
        raise serializers.ValidationError("Display name can only contain letters, numbers, spaces and . ' - &")
    return name


def clean_pk_phone(value):
    """Pakistani mobile number in any common spelling (0300 1234567,
    0300-1234567, +92 300 1234567, 923001234567), stored as +923001234567.
    Blank means "no phone" and is stored as None (the column is unique)."""
    raw = (value or "").strip()
    if not raw:
        return None
    digits = re.sub(r"[\s\-()]", "", raw)
    if digits.startswith("+92"):
        local = digits[3:]
    elif digits.startswith("0092"):
        local = digits[4:]
    elif digits.startswith("92") and len(digits) == 12:
        local = digits[2:]
    elif digits.startswith("0"):
        local = digits[1:]
    else:
        local = None
    if local is None or not re.fullmatch(r"3\d{9}", local):
        raise serializers.ValidationError("Enter a valid Pakistani mobile number, e.g. 03001234567.")
    return f"+92{local}"


def clean_cnic(value):
    """13-digit CNIC, with or without dashes, stored as 12345-1234567-1.
    Blank is stored as None (the column is unique)."""
    raw = (value or "").strip()
    if not raw:
        return None
    digits = re.sub(r"[\s\-]", "", raw)
    if not re.fullmatch(r"\d{13}", digits):
        raise serializers.ValidationError("CNIC must be 13 digits, e.g. 35202-1234567-1.")
    return f"{digits[:5]}-{digits[5:12]}-{digits[12]}"


def clean_pvmc_license(value):
    """PVMC registration numbers vary in layout, so this only rules out
    junk: 3 to 30 characters of letters, digits, / and -, with a digit."""
    licence = _collapse_spaces(value).upper()
    if not re.fullmatch(r"[A-Z0-9/\- ]{3,30}", licence) or not any(c.isdigit() for c in licence):
        raise serializers.ValidationError("Enter your PVMC registration number as printed on your certificate.")
    return licence


MAX_CONSULTATION_FEE = Decimal("50000")


def clean_consultation_fee(value):
    if value is None:
        return value
    if not Decimal("0") <= value <= MAX_CONSULTATION_FEE:
        raise serializers.ValidationError("Consultation fee must be between Rs. 0 and Rs. 50,000.")
    return value


def clean_short_text(value, label, min_length=2, max_length=255, required=True):
    text = _collapse_spaces(value)
    if not text:
        if required:
            raise serializers.ValidationError(f"{label} is required.")
        return ""
    if len(text) < min_length or not any(c.isalpha() for c in text):
        raise serializers.ValidationError(f"Enter a real {label.lower()}.")
    if len(text) > max_length:
        raise serializers.ValidationError(f"{label} must be {max_length} characters or less.")
    return text
