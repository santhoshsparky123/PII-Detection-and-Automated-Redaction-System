"""Regex-based PII detection engine with structural and checksum validation."""

import ipaddress
import re
import uuid
from typing import Dict, List, Optional, Set, Tuple

from app.schemas.entities import DetectedEntity, DetectionEvidence
from app.utils.entity_registry import ENTITY_REGISTRY


# Verhoeff algorithm tables for Aadhaar validation
_VERHOEFF_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
    [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
    [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]

_VERHOEFF_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
    [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
    [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]


def verhoeff_check(num_str: str) -> bool:
    """Validate a numeric string using the Verhoeff checksum algorithm."""
    digits = re.sub(r"\D", "", num_str)
    if len(digits) != 12 or digits[0] in ("0", "1"):
        return False
    c = 0
    for i, item in enumerate(reversed(digits)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[i % 8][int(item)]]
    return c == 0


def luhn_check(num_str: str) -> bool:
    """Validate a payment card number using the Luhn checksum algorithm."""
    digits = re.sub(r"\D", "", num_str)
    if not (13 <= len(digits) <= 19):
        return False
    total = 0
    reverse_digits = digits[::-1]
    for idx, ch in enumerate(reverse_digits):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


_UPI_HANDLES = {
    "okaxis", "oksbi", "okicici", "okhdfcbank", "ybl", "ibl", "axl",
    "paytm", "upi", "sbi", "hdfcbank", "icici", "kotak", "apl", "fbl",
    "pingpay", "axisbank", "indus", "federal", "barodampay", "cbin",
    "mahb", "cnrb", "pnb", "unionbank", "idfcbank", "aubank", "jupiteraxis",
    "slice", "cred", "freecharge", "airtel", "jio", "postbank",
}

_PAN_ENTITY_TYPES = set("PCHABGJLFT")


class RegexDetector:
    """Independent, reusable regex-based PII detector with checksum/format validation."""

    # Compiled regex patterns
    EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
    UPI_RE = re.compile(r"\b([A-Za-z0-9.\-_]{2,64})@([A-Za-z]{2,32})\b")
    INDIAN_PHONE_RE = re.compile(
        r"(?<!\d)(?:\+91[\s\-]?|0091[\s\-]?|91[\s\-]?|0)?([6-9]\d{4}[\s\-]?\d{5})(?!\d)"
    )
    AADHAAR_RE = re.compile(r"(?<!\d)([2-9]\d{3}[\s\-]?\d{4}[\s\-]?\d{4})(?!\d)")
    PAN_RE = re.compile(r"\b([A-Z]{5}[0-9]{4}[A-Z])\b")
    IFSC_RE = re.compile(r"\b([A-Z]{4}0[A-Z0-9]{6})\b")
    PASSPORT_RE = re.compile(r"\b([A-PR-WY][1-9]\d{6})\b")
    VOTER_ID_RE = re.compile(r"\b([A-Z]{3}[0-9]{7})\b")
    DL_RE = re.compile(r"\b([A-Z]{2}[0-9]{2}[\s\-]?(?:19|20)[0-9]{2}[0-9]{7})\b")
    CARD_RE = re.compile(r"(?<!\d)(\d{4}[\s\-]?\d{4}[\s\-]?\d{4}[\s\-]?\d{1,7}|\d{13,19})(?!\d)")
    IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
    IPV6_RE = re.compile(r"(?<![A-Za-z0-9:])(?:[0-9A-Fa-f]{1,4}:){2,7}[0-9A-Fa-f]{0,4}(?![A-Za-z0-9:])")
    MAC_RE = re.compile(r"\b(?:[0-9A-Fa-f]{2}[:\-]){5}[0-9A-Fa-f]{2}\b")
    PIN_RE = re.compile(r"(?<!\d)([1-9]\d{5})(?!\d)")
    BANK_ACC_RE = re.compile(r"(?<!\d)(\d{9,18})(?!\d)")

    # Prefixed or context-dependent IDs
    EMP_PREFIX_RE = re.compile(r"\b(EMP[\-_]?\d{3,8})\b", re.IGNORECASE)
    STU_PREFIX_RE = re.compile(r"\b(STU[\-_]?\d{3,8})\b", re.IGNORECASE)
    PAT_PREFIX_RE = re.compile(r"\b((?:PAT|MRN|UHID)[\-_]?\d{3,8})\b", re.IGNORECASE)

    # API key patterns
    API_KEY_RE = re.compile(
        r"\b(sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,}|AIza[0-9A-Za-z\-_]{35}|xox[baprs]-[0-9A-Za-z\-]{10,})\b"
    )

    # Context-dependent field patterns (capture group 1 is the sensitive value)
    PASSWORD_CTX_RE = re.compile(
        r"(?i)\b(?:password|passwd|pwd|passcode|pin)\s*[:=]\s*([^\s,;]+)"
    )
    USERNAME_CTX_RE = re.compile(
        r"(?i)\b(?:username|user\s*id|login\s*id)\s*[:=]\s*([A-Za-z0-9._\-@]{3,40})"
    )
    DOB_CTX_RE = re.compile(
        r"(?i)\b(?:dob|date\s+of\s+birth|birth\s*date|born\s+on)\s*[:=\-]?\s*"
        r"(\d{1,2}[\/\-\s](?:[A-Za-z]{3,9}|\d{1,2})[\/\-\s]\d{2,4}|\d{4}[\/\-]\d{1,2}[\/\-]\d{1,2})"
    )
    EMP_CTX_RE = re.compile(
        r"(?i)\b(?:employee\s*id|emp\s*id|staff\s*id|employee\s*code)\s*[:=#]?\s*([A-Za-z0-9\-_]{3,20})"
    )
    STU_CTX_RE = re.compile(
        r"(?i)\b(?:student\s*id|registration\s*(?:no|number|id)|roll\s*(?:no|number))\s*[:=#]?\s*([A-Za-z0-9\-_]{3,20})"
    )
    PAT_CTX_RE = re.compile(
        r"(?i)\b(?:patient\s*id|medical\s*record\s*(?:no|number)|mrn|uhid)\s*[:=#]?\s*([A-Za-z0-9\-_]{3,20})"
    )

    def _window(self, text: str, start: int, end: int, radius: int = 35) -> str:
        line_start = text.rfind("\n", 0, start) + 1
        line_end = text.find("\n", end)
        if line_end == -1:
            line_end = len(text)
        w_start = max(line_start, start - radius)
        w_end = min(line_end, end + radius)
        return text[w_start:w_end].lower()

    def _make_entity(
        self,
        text: str,
        entity_type: str,
        start: int,
        end: int,
        validation_status: str,
        reason: str,
        pattern_name: str,
        heuristic_score: float,
        confidence_tier: str = "pattern",
    ) -> DetectedEntity:
        info = ENTITY_REGISTRY.get(entity_type)
        risk = info.default_risk_level if info else "medium"
        return DetectedEntity(
            id=f"ent_{uuid.uuid4().hex[:12]}",
            text=text[start:end],
            entity_type=entity_type,
            start=start,
            end=end,
            score=None,  # Regex detections do not fabricate ML probabilities; heuristic stored in evidence
            source="regex",
            validation_status=validation_status,
            risk_level=risk,
            confidence_tier=confidence_tier,
            selected=True,
            page_number=None,
            bounding_boxes=[],
            reason=reason,
            evidence=DetectionEvidence(
                regex_pattern=pattern_name,
                regex_validation=validation_status,
                heuristic_score=heuristic_score,
            ),
        )

    def detect(self, text: str, enabled_categories: Optional[Set[str]] = None) -> List[DetectedEntity]:
        if not text:
            return []

        results: List[DetectedEntity] = []

        def is_enabled(cat: str) -> bool:
            return enabled_categories is None or cat in enabled_categories

        # 1. UPI IDs (check before email so @okaxis etc. are classified as UPI_ID)
        upi_spans: List[Tuple[int, int]] = []
        if is_enabled("UPI_ID"):
            for m in self.UPI_RE.finditer(text):
                handle = m.group(2).lower()
                if handle in _UPI_HANDLES:
                    s, e = m.start(), m.end()
                    upi_spans.append((s, e))
                    results.append(
                        self._make_entity(
                            text,
                            "UPI_ID",
                            s,
                            e,
                            "format_valid",
                            f"Matched UPI ID pattern with known PSP handle @{handle}",
                            "upi",
                            0.95,
                        )
                    )

        # 2. Emails
        if is_enabled("EMAIL"):
            for m in self.EMAIL_RE.finditer(text):
                s, e = m.start(), m.end()
                if any(s == us and e == ue for us, ue in upi_spans):
                    continue
                results.append(
                    self._make_entity(
                        text,
                        "EMAIL",
                        s,
                        e,
                        "format_valid",
                        "Matched email address pattern",
                        "email",
                        0.96,
                    )
                )

        # 3. API Keys
        if is_enabled("API_KEY"):
            for m in self.API_KEY_RE.finditer(text):
                results.append(
                    self._make_entity(
                        text,
                        "API_KEY",
                        m.start(1),
                        m.end(1),
                        "format_valid",
                        "Matched known API key/token prefix pattern",
                        "api_key",
                        0.97,
                    )
                )

        # 4. Aadhaar Number (with Verhoeff checksum + context check)
        if is_enabled("AADHAAR_NUMBER"):
            for m in self.AADHAAR_RE.finditer(text):
                s, e = m.start(1), m.end(1)
                val = m.group(1)
                ctx = self._window(text, s, e)
                has_ctx = any(k in ctx for k in ("aadhaar", "aadhar", "uid", "uidai"))
                if verhoeff_check(val):
                    results.append(
                        self._make_entity(
                            text,
                            "AADHAAR_NUMBER",
                            s,
                            e,
                            "checksum_valid",
                            "Matched 12-digit Aadhaar format and passed Verhoeff checksum validation",
                            "aadhaar",
                            0.97 if has_ctx else 0.90,
                        )
                    )
                elif has_ctx:
                    results.append(
                        self._make_entity(
                            text,
                            "AADHAAR_NUMBER",
                            s,
                            e,
                            "format_valid_checksum_failed",
                            "Matched 12-digit Aadhaar format near Aadhaar/UID keyword (Verhoeff checksum failed)",
                            "aadhaar",
                            0.72,
                            confidence_tier="medium",
                        )
                    )

        # 5. Credit / Debit Cards (Luhn checksum)
        if is_enabled("CREDIT_CARD") or is_enabled("DEBIT_CARD"):
            for m in self.CARD_RE.finditer(text):
                s, e = m.start(1), m.end(1)
                val = m.group(1)
                digits = re.sub(r"\D", "", val)
                if len(digits) == 12 and verhoeff_check(val):
                    continue  # Avoid colliding with valid Aadhaar
                if luhn_check(val):
                    ctx = self._window(text, s, e)
                    is_debit = "debit" in ctx
                    cat = "DEBIT_CARD" if (is_debit and is_enabled("DEBIT_CARD")) else "CREDIT_CARD"
                    if not is_enabled(cat):
                        continue
                    results.append(
                        self._make_entity(
                            text,
                            cat,
                            s,
                            e,
                            "checksum_valid",
                            f"Matched {len(digits)}-digit payment card pattern and passed Luhn checksum",
                            "payment_card",
                            0.94,
                        )
                    )

        # 6. PAN Number
        if is_enabled("PAN_NUMBER"):
            for m in self.PAN_RE.finditer(text):
                s, e = m.start(1), m.end(1)
                val = m.group(1)
                fourth_valid = val[3] in _PAN_ENTITY_TYPES
                status = "format_valid" if fourth_valid else "format_partial"
                results.append(
                    self._make_entity(
                        text,
                        "PAN_NUMBER",
                        s,
                        e,
                        status,
                        "Matched Indian PAN structural pattern (5 letters, 4 digits, 1 letter)",
                        "pan",
                        0.96 if fourth_valid else 0.78,
                    )
                )

        # 7. IFSC Code
        if is_enabled("IFSC_CODE"):
            for m in self.IFSC_RE.finditer(text):
                s, e = m.start(1), m.end(1)
                results.append(
                    self._make_entity(
                        text,
                        "IFSC_CODE",
                        s,
                        e,
                        "format_valid",
                        "Matched 11-character Indian IFSC code format",
                        "ifsc",
                        0.95,
                    )
                )

        # 8. Indian Phone Numbers
        if is_enabled("PHONE_NUMBER"):
            for m in self.INDIAN_PHONE_RE.finditer(text):
                s, e = m.start(), m.end()
                ctx = self._window(text, s, e)
                has_non_pii_ctx = any(k in ctx for k in ("invoice", "product", "order", "sku", "ref", "reference"))
                has_phone_ctx = any(k in ctx for k in ("phone", "mobile", "contact", "tel", "call", "whatsapp", "+91"))
                if has_non_pii_ctx and not has_phone_ctx:
                    score = 0.55
                    tier = "low"
                    reason = "Matched 10-digit Indian mobile pattern near non-PII reference keyword"
                else:
                    score = 0.94 if has_phone_ctx else 0.86
                    tier = "pattern"
                    reason = "Matched Indian mobile number pattern"
                results.append(
                    self._make_entity(
                        text,
                        "PHONE_NUMBER",
                        s,
                        e,
                        "format_valid",
                        reason,
                        "indian_phone",
                        score,
                        confidence_tier=tier,
                    )
                )

        # 9. Indian Passport
        if is_enabled("PASSPORT_NUMBER"):
            for m in self.PASSPORT_RE.finditer(text):
                s, e = m.start(1), m.end(1)
                ctx = self._window(text, s, e)
                if "passport" in ctx:
                    results.append(
                        self._make_entity(
                            text,
                            "PASSPORT_NUMBER",
                            s,
                            e,
                            "format_valid",
                            "Matched Indian passport pattern near passport keyword",
                            "indian_passport",
                            0.90,
                        )
                    )

        # 10. Voter ID
        if is_enabled("VOTER_ID"):
            for m in self.VOTER_ID_RE.finditer(text):
                s, e = m.start(1), m.end(1)
                ctx = self._window(text, s, e)
                if any(k in ctx for k in ("voter", "epic", "election")):
                    results.append(
                        self._make_entity(
                            text,
                            "VOTER_ID",
                            s,
                            e,
                            "format_valid",
                            "Matched Indian Voter ID (EPIC) format near voter keyword",
                            "voter_id",
                            0.90,
                        )
                    )

        # 11. Driving License
        if is_enabled("DRIVING_LICENSE"):
            for m in self.DL_RE.finditer(text):
                s, e = m.start(1), m.end(1)
                ctx = self._window(text, s, e)
                if any(k in ctx for k in ("driving", "license", "licence", "dl ")):
                    results.append(
                        self._make_entity(
                            text,
                            "DRIVING_LICENSE",
                            s,
                            e,
                            "format_valid",
                            "Matched Indian driving license format near license keyword",
                            "indian_dl",
                            0.88,
                        )
                    )

        # 12. IPv4 and IPv6
        if is_enabled("IP_ADDRESS"):
            for m in self.IPV4_RE.finditer(text):
                val = m.group(0)
                try:
                    ipaddress.IPv4Address(val)
                    results.append(
                        self._make_entity(
                            text,
                            "IP_ADDRESS",
                            m.start(),
                            m.end(),
                            "ipaddress_valid",
                            "Validated IPv4 address using Python ipaddress module",
                            "ipv4",
                            0.95,
                        )
                    )
                except ValueError:
                    pass

            for m in self.IPV6_RE.finditer(text):
                val = m.group(0)
                if ":" not in val or len(val) < 4:
                    continue
                try:
                    ipaddress.IPv6Address(val)
                    results.append(
                        self._make_entity(
                            text,
                            "IP_ADDRESS",
                            m.start(),
                            m.end(),
                            "ipaddress_valid",
                            "Validated IPv6 address using Python ipaddress module",
                            "ipv6",
                            0.94,
                        )
                    )
                except ValueError:
                    pass

        # 13. MAC Address
        if is_enabled("MAC_ADDRESS"):
            for m in self.MAC_RE.finditer(text):
                results.append(
                    self._make_entity(
                        text,
                        "MAC_ADDRESS",
                        m.start(),
                        m.end(),
                        "format_valid",
                        "Matched IEEE 802 MAC address pattern",
                        "mac",
                        0.95,
                    )
                )

        # 14. Postal PIN Code (context-required)
        if is_enabled("POSTAL_CODE"):
            for m in self.PIN_RE.finditer(text):
                s, e = m.start(1), m.end(1)
                ctx = self._window(text, s, e)
                if any(k in ctx for k in ("pin", "postal", "zip", "pincode", "address", "chennai", "mumbai", "delhi", "bangalore", "bengaluru", "hyderabad", "kolkata")):
                    results.append(
                        self._make_entity(
                            text,
                            "POSTAL_CODE",
                            s,
                            e,
                            "context_validated",
                            "Matched 6-digit Indian PIN code near address/postal keyword",
                            "indian_pin",
                            0.84,
                        )
                    )

        # 15. Bank Account Number (context-required)
        if is_enabled("BANK_ACCOUNT"):
            for m in self.BANK_ACC_RE.finditer(text):
                s, e = m.start(1), m.end(1)
                digits = m.group(1)
                if len(digits) == 10 and digits[0] in "6789":
                    continue  # Likely phone number
                if len(digits) == 12 and verhoeff_check(digits):
                    continue  # Likely Aadhaar
                if luhn_check(digits):
                    continue  # Likely card
                ctx = self._window(text, s, e)
                if any(k in ctx for k in ("account", "a/c", "bank", "beneficiary", "ifsc", "savings", "current")):
                    results.append(
                        self._make_entity(
                            text,
                            "BANK_ACCOUNT",
                            s,
                            e,
                            "context_validated",
                            "Matched 9-18 digit number near bank/account keyword",
                            "bank_account_context",
                            0.85,
                        )
                    )

        # 16. Employee / Student / Patient IDs
        if is_enabled("EMPLOYEE_ID"):
            seen_emp = set()
            for m in self.EMP_PREFIX_RE.finditer(text):
                s, e = m.start(1), m.end(1)
                seen_emp.add((s, e))
                results.append(
                    self._make_entity(
                        text,
                        "EMPLOYEE_ID",
                        s,
                        e,
                        "format_valid",
                        "Matched EMP-prefixed employee identifier",
                        "employee_id_prefix",
                        0.93,
                    )
                )
            for m in self.EMP_CTX_RE.finditer(text):
                s, e = m.start(1), m.end(1)
                if (s, e) not in seen_emp:
                    results.append(
                        self._make_entity(
                            text,
                            "EMPLOYEE_ID",
                            s,
                            e,
                            "context_validated",
                            "Matched identifier near employee/staff ID label",
                            "employee_id_context",
                            0.88,
                        )
                    )

        if is_enabled("STUDENT_ID"):
            seen_stu = set()
            for m in self.STU_PREFIX_RE.finditer(text):
                s, e = m.start(1), m.end(1)
                seen_stu.add((s, e))
                results.append(
                    self._make_entity(
                        text,
                        "STUDENT_ID",
                        s,
                        e,
                        "format_valid",
                        "Matched STU-prefixed student identifier",
                        "student_id_prefix",
                        0.93,
                    )
                )
            for m in self.STU_CTX_RE.finditer(text):
                s, e = m.start(1), m.end(1)
                if (s, e) not in seen_stu:
                    results.append(
                        self._make_entity(
                            text,
                            "STUDENT_ID",
                            s,
                            e,
                            "context_validated",
                            "Matched identifier near student/registration ID label",
                            "student_id_context",
                            0.88,
                        )
                    )

        if is_enabled("PATIENT_ID"):
            seen_pat = set()
            for m in self.PAT_PREFIX_RE.finditer(text):
                s, e = m.start(1), m.end(1)
                seen_pat.add((s, e))
                results.append(
                    self._make_entity(
                        text,
                        "PATIENT_ID",
                        s,
                        e,
                        "format_valid",
                        "Matched PAT/MRN/UHID-prefixed patient identifier",
                        "patient_id_prefix",
                        0.93,
                    )
                )
            for m in self.PAT_CTX_RE.finditer(text):
                s, e = m.start(1), m.end(1)
                if (s, e) not in seen_pat:
                    results.append(
                        self._make_entity(
                            text,
                            "PATIENT_ID",
                            s,
                            e,
                            "context_validated",
                            "Matched identifier near patient/MRN label",
                            "patient_id_context",
                            0.88,
                        )
                    )

        # 17. Context-dependent Password, Username, DOB
        if is_enabled("PASSWORD"):
            for m in self.PASSWORD_CTX_RE.finditer(text):
                results.append(
                    self._make_entity(
                        text,
                        "PASSWORD",
                        m.start(1),
                        m.end(1),
                        "context_validated",
                        "Matched value following password/passcode label",
                        "password_context",
                        0.90,
                    )
                )

        if is_enabled("USERNAME"):
            for m in self.USERNAME_CTX_RE.finditer(text):
                results.append(
                    self._make_entity(
                        text,
                        "USERNAME",
                        m.start(1),
                        m.end(1),
                        "context_validated",
                        "Matched value following username/login label",
                        "username_context",
                        0.85,
                    )
                )

        if is_enabled("DATE_OF_BIRTH"):
            for m in self.DOB_CTX_RE.finditer(text):
                results.append(
                    self._make_entity(
                        text,
                        "DATE_OF_BIRTH",
                        m.start(1),
                        m.end(1),
                        "context_validated",
                        "Matched date following date-of-birth label",
                        "dob_context",
                        0.90,
                    )
                )

        return results
