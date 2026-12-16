"""Contextual validation for detected PII entities."""

from typing import List
from app.schemas.entities import DetectedEntity


_POSITIVE_KEYWORDS = {
    "PHONE_NUMBER": ("phone", "mobile", "contact", "tel", "call", "whatsapp", "cell"),
    "AADHAAR_NUMBER": ("aadhaar", "aadhar", "uid", "uidai"),
    "PAN_NUMBER": ("pan", "tax", "income tax", "permanent account"),
    "BANK_ACCOUNT": ("account", "bank", "beneficiary", "a/c", "ifsc", "savings", "current"),
    "EMPLOYEE_ID": ("employee", "staff", "emp", "hr", "worker"),
    "STUDENT_ID": ("student", "registration", "roll", "enrollment", "university", "college"),
    "PATIENT_ID": ("patient", "mrn", "uhid", "medical", "hospital", "clinic"),
    "DATE_OF_BIRTH": ("dob", "date of birth", "birth", "born"),
    "POSTAL_CODE": ("pin", "postal", "zip", "address", "city", "state"),
    "PASSWORD": ("password", "passwd", "pwd", "passcode", "secret"),
    "CREDIT_CARD": ("card", "credit", "visa", "mastercard", "rupay", "amex"),
    "DEBIT_CARD": ("debit", "atm", "card"),
}

_NEGATIVE_KEYWORDS = (
    "invoice",
    "product",
    "order",
    "reference",
    "ref no",
    "sku",
    "serial",
    "model",
    "tracking",
    "ticket",
    "receipt",
)


class ContextValidator:
    """Adjusts entity confidence and explanations using surrounding context keywords."""

    def validate(self, text: str, entities: List[DetectedEntity], window_size: int = 35) -> List[DetectedEntity]:
        if not text or not entities:
            return entities

        text_len = len(text)
        for ent in entities:
            line_start = text.rfind("\n", 0, ent.start) + 1
            line_end = text.find("\n", ent.end)
            if line_end == -1:
                line_end = text_len
            ctx_start = max(line_start, ent.start - window_size)
            ctx_end = min(line_end, ent.end + window_size)
            window = (text[ctx_start:ent.start] + " " + text[ent.end:ctx_end]).lower()

            pos_kws = _POSITIVE_KEYWORDS.get(ent.entity_type, ())
            matched_pos = [kw for kw in pos_kws if kw in window]
            matched_neg = [kw for kw in _NEGATIVE_KEYWORDS if kw in window]

            if matched_pos and not matched_neg:
                if ent.score is not None:
                    ent.score = round(min(0.99, ent.score + 0.06), 4)
                elif ent.evidence.heuristic_score is not None:
                    ent.evidence.heuristic_score = round(min(0.99, ent.evidence.heuristic_score + 0.04), 4)
                ent.evidence.context_adjustment = f"reinforced_by:{matched_pos[0]}"
                if matched_pos[0] not in ent.reason.lower():
                    ent.reason = f"{ent.reason}; reinforced by nearby '{matched_pos[0]}' keyword"

            elif matched_neg and not matched_pos:
                if ent.score is not None:
                    ent.score = round(max(0.05, ent.score - 0.15), 4)
                elif ent.evidence.heuristic_score is not None:
                    ent.evidence.heuristic_score = round(max(0.10, ent.evidence.heuristic_score - 0.20), 4)
                ent.evidence.context_adjustment = f"weakened_by:{matched_neg[0]}"
                ent.reason = f"{ent.reason}; ambiguous near non-PII keyword '{matched_neg[0]}'"

            # Recompute confidence tier for AI-scored entities
            if ent.score is not None:
                if ent.score >= 0.95:
                    ent.confidence_tier = "high"
                elif ent.score >= 0.70:
                    ent.confidence_tier = "medium"
                else:
                    ent.confidence_tier = "low"

        return entities
