"""Centralized PII Entity Registry for PrivacyShield AI."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass(frozen=True)
class EntityCategoryInfo:
    category: str
    display_name: str
    group: str
    description: str
    color: str
    gliner_labels: List[str] = field(default_factory=list)
    regex_recognizers: List[str] = field(default_factory=list)
    default_risk_level: str = "medium"
    enabled_by_default: bool = True
    support_level: str = "hybrid"  # reliable_pattern | hybrid | experimental_zero_shot


ENTITY_REGISTRY: Dict[str, EntityCategoryInfo] = {
    # Personal Information
    "PERSON": EntityCategoryInfo(
        category="PERSON",
        display_name="Full Name",
        group="Personal Information",
        description="Full personal name of an individual.",
        color="#8B5CF6",  # Purple
        gliner_labels=["name", "person", "full name"],
        regex_recognizers=[],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="hybrid",
    ),
    "FIRST_NAME": EntityCategoryInfo(
        category="FIRST_NAME",
        display_name="First Name",
        group="Personal Information",
        description="Given or first name of an individual.",
        color="#A78BFA",
        gliner_labels=["first name"],
        regex_recognizers=[],
        default_risk_level="medium",
        enabled_by_default=True,
        support_level="experimental_zero_shot",
    ),
    "LAST_NAME": EntityCategoryInfo(
        category="LAST_NAME",
        display_name="Last Name",
        group="Personal Information",
        description="Family or surname of an individual.",
        color="#7C3AED",
        gliner_labels=["last name"],
        regex_recognizers=[],
        default_risk_level="medium",
        enabled_by_default=True,
        support_level="experimental_zero_shot",
    ),
    "DATE_OF_BIRTH": EntityCategoryInfo(
        category="DATE_OF_BIRTH",
        display_name="Date of Birth",
        group="Personal Information",
        description="Birth date of an individual.",
        color="#EC4899",  # Pink
        gliner_labels=["dob", "date of birth"],
        regex_recognizers=["dob_context"],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="hybrid",
    ),
    "AGE": EntityCategoryInfo(
        category="AGE",
        display_name="Age",
        group="Personal Information",
        description="Age of an individual.",
        color="#F472B6",
        gliner_labels=["age"],
        regex_recognizers=[],
        default_risk_level="low",
        enabled_by_default=False,
        support_level="experimental_zero_shot",
    ),
    "GENDER": EntityCategoryInfo(
        category="GENDER",
        display_name="Gender",
        group="Personal Information",
        description="Gender identity or sex designation.",
        color="#F9A8D4",
        gliner_labels=["gender"],
        regex_recognizers=[],
        default_risk_level="low",
        enabled_by_default=False,
        support_level="experimental_zero_shot",
    ),

    # Contact Information
    "EMAIL": EntityCategoryInfo(
        category="EMAIL",
        display_name="Email Address",
        group="Contact Information",
        description="Electronic mail address.",
        color="#3B82F6",  # Blue
        gliner_labels=["email address", "email"],
        regex_recognizers=["email"],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="reliable_pattern",
    ),
    "PHONE_NUMBER": EntityCategoryInfo(
        category="PHONE_NUMBER",
        display_name="Phone Number",
        group="Contact Information",
        description="Telephone or mobile number.",
        color="#10B981",  # Green
        gliner_labels=["phone number", "mobile number"],
        regex_recognizers=["indian_phone", "intl_phone"],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="hybrid",
    ),
    "ADDRESS": EntityCategoryInfo(
        category="ADDRESS",
        display_name="Street Address",
        group="Contact Information",
        description="Physical street or residential address.",
        color="#14B8A6",  # Teal
        gliner_labels=["location address", "address", "street address"],
        regex_recognizers=[],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="experimental_zero_shot",
    ),
    "CITY": EntityCategoryInfo(
        category="CITY",
        display_name="City",
        group="Contact Information",
        description="City or municipality name.",
        color="#2DD4BF",
        gliner_labels=["city"],
        regex_recognizers=[],
        default_risk_level="low",
        enabled_by_default=False,
        support_level="experimental_zero_shot",
    ),
    "POSTAL_CODE": EntityCategoryInfo(
        category="POSTAL_CODE",
        display_name="Postal / PIN Code",
        group="Contact Information",
        description="Postal or Indian PIN code.",
        color="#0D9488",
        gliner_labels=["postal code", "zip code"],
        regex_recognizers=["indian_pin"],
        default_risk_level="medium",
        enabled_by_default=True,
        support_level="hybrid",
    ),

    # Government Identifiers
    "AADHAAR_NUMBER": EntityCategoryInfo(
        category="AADHAAR_NUMBER",
        display_name="Aadhaar Number",
        group="Government Identifiers",
        description="12-digit Indian Aadhaar unique identification number.",
        color="#EF4444",  # Red
        gliner_labels=["Aadhaar number"],
        regex_recognizers=["aadhaar"],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="reliable_pattern",
    ),
    "PAN_NUMBER": EntityCategoryInfo(
        category="PAN_NUMBER",
        display_name="PAN Number",
        group="Government Identifiers",
        description="10-character Indian Permanent Account Number.",
        color="#F97316",  # Orange
        gliner_labels=["PAN number"],
        regex_recognizers=["pan"],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="reliable_pattern",
    ),
    "PASSPORT_NUMBER": EntityCategoryInfo(
        category="PASSPORT_NUMBER",
        display_name="Passport Number",
        group="Government Identifiers",
        description="Government-issued passport identifier.",
        color="#DC2626",
        gliner_labels=["passport number"],
        regex_recognizers=["indian_passport"],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="hybrid",
    ),
    "VOTER_ID": EntityCategoryInfo(
        category="VOTER_ID",
        display_name="Voter ID (EPIC)",
        group="Government Identifiers",
        description="Indian Elector's Photo Identity Card number.",
        color="#EA580C",
        gliner_labels=["voter ID"],
        regex_recognizers=["voter_id"],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="hybrid",
    ),
    "DRIVING_LICENSE": EntityCategoryInfo(
        category="DRIVING_LICENSE",
        display_name="Driving License",
        group="Government Identifiers",
        description="Government-issued driving license number.",
        color="#C2410C",
        gliner_labels=["driver license", "driving license"],
        regex_recognizers=["indian_dl"],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="hybrid",
    ),

    # Financial Information
    "BANK_ACCOUNT": EntityCategoryInfo(
        category="BANK_ACCOUNT",
        display_name="Bank Account Number",
        group="Financial Information",
        description="Bank account identifier (context-validated).",
        color="#F59E0B",  # Amber
        gliner_labels=["bank account", "bank account number"],
        regex_recognizers=["bank_account_context"],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="hybrid",
    ),
    "CREDIT_CARD": EntityCategoryInfo(
        category="CREDIT_CARD",
        display_name="Credit Card Number",
        group="Financial Information",
        description="Payment credit card number (Luhn-validated).",
        color="#D97706",
        gliner_labels=["credit card number"],
        regex_recognizers=["payment_card"],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="reliable_pattern",
    ),
    "DEBIT_CARD": EntityCategoryInfo(
        category="DEBIT_CARD",
        display_name="Debit Card Number",
        group="Financial Information",
        description="Payment debit card number (Luhn-validated with context).",
        color="#B45309",
        gliner_labels=["debit card number"],
        regex_recognizers=["debit_card_context"],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="hybrid",
    ),
    "IFSC_CODE": EntityCategoryInfo(
        category="IFSC_CODE",
        display_name="IFSC Code",
        group="Financial Information",
        description="11-character Indian Financial System Code.",
        color="#EAB308",
        gliner_labels=["IFSC code"],
        regex_recognizers=["ifsc"],
        default_risk_level="medium",
        enabled_by_default=True,
        support_level="reliable_pattern",
    ),
    "UPI_ID": EntityCategoryInfo(
        category="UPI_ID",
        display_name="UPI ID",
        group="Financial Information",
        description="Unified Payments Interface virtual payment address.",
        color="#CA8A04",
        gliner_labels=["UPI ID"],
        regex_recognizers=["upi"],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="reliable_pattern",
    ),

    # Digital Information
    "IP_ADDRESS": EntityCategoryInfo(
        category="IP_ADDRESS",
        display_name="IP Address",
        group="Digital Information",
        description="IPv4 or IPv6 network address.",
        color="#06B6D4",  # Cyan
        gliner_labels=["ip address", "IP address"],
        regex_recognizers=["ipv4", "ipv6"],
        default_risk_level="medium",
        enabled_by_default=True,
        support_level="reliable_pattern",
    ),
    "MAC_ADDRESS": EntityCategoryInfo(
        category="MAC_ADDRESS",
        display_name="MAC Address",
        group="Digital Information",
        description="Hardware network interface MAC address.",
        color="#0891B2",
        gliner_labels=["mac address"],
        regex_recognizers=["mac"],
        default_risk_level="medium",
        enabled_by_default=True,
        support_level="reliable_pattern",
    ),
    "USERNAME": EntityCategoryInfo(
        category="USERNAME",
        display_name="Username",
        group="Digital Information",
        description="Account username or login handle.",
        color="#6366F1",  # Indigo
        gliner_labels=["username"],
        regex_recognizers=["username_context"],
        default_risk_level="medium",
        enabled_by_default=True,
        support_level="experimental_zero_shot",
    ),
    "PASSWORD": EntityCategoryInfo(
        category="PASSWORD",
        display_name="Password",
        group="Digital Information",
        description="Secret password or passphrase.",
        color="#BE123C",  # Rose
        gliner_labels=["password"],
        regex_recognizers=["password_context"],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="hybrid",
    ),
    "API_KEY": EntityCategoryInfo(
        category="API_KEY",
        display_name="API Key / Token",
        group="Digital Information",
        description="Secret API key, token, or credential.",
        color="#9F1239",
        gliner_labels=["api key"],
        regex_recognizers=["api_key"],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="reliable_pattern",
    ),

    # Organizational and Medical Identifiers
    "EMPLOYEE_ID": EntityCategoryInfo(
        category="EMPLOYEE_ID",
        display_name="Employee ID",
        group="Organizational & Medical Identifiers",
        description="Organization-issued employee identifier.",
        color="#0284C7",
        gliner_labels=["employee ID"],
        regex_recognizers=["employee_id_context"],
        default_risk_level="medium",
        enabled_by_default=True,
        support_level="hybrid",
    ),
    "STUDENT_ID": EntityCategoryInfo(
        category="STUDENT_ID",
        display_name="Student ID",
        group="Organizational & Medical Identifiers",
        description="Academic institution student or registration identifier.",
        color="#0369A1",
        gliner_labels=["student ID"],
        regex_recognizers=["student_id_context"],
        default_risk_level="medium",
        enabled_by_default=True,
        support_level="hybrid",
    ),
    "PATIENT_ID": EntityCategoryInfo(
        category="PATIENT_ID",
        display_name="Patient ID",
        group="Organizational & Medical Identifiers",
        description="Healthcare patient or medical record identifier.",
        color="#E11D48",
        gliner_labels=["patient ID", "medical record number"],
        regex_recognizers=["patient_id_context"],
        default_risk_level="high",
        enabled_by_default=True,
        support_level="hybrid",
    ),
    "ORGANIZATION": EntityCategoryInfo(
        category="ORGANIZATION",
        display_name="Organization",
        group="Organizational & Medical Identifiers",
        description="Company, institution, or organization name.",
        color="#64748B",  # Slate
        gliner_labels=["organization", "company"],
        regex_recognizers=[],
        default_risk_level="low",
        enabled_by_default=False,
        support_level="experimental_zero_shot",
    ),
}


# Build reverse lookup from GLiNER label (lowercase) to canonical category
GLINER_LABEL_TO_CATEGORY: Dict[str, str] = {}
for _cat, _info in ENTITY_REGISTRY.items():
    for _lbl in _info.gliner_labels:
        GLINER_LABEL_TO_CATEGORY[_lbl.lower()] = _cat


def get_default_enabled_categories() -> List[str]:
    return [cat for cat, info in ENTITY_REGISTRY.items() if info.enabled_by_default]


def get_all_categories() -> List[str]:
    return list(ENTITY_REGISTRY.keys())


def get_gliner_labels_for_categories(enabled_categories: Optional[List[str]] = None) -> List[str]:
    """Return deduplicated GLiNER labels for the given enabled categories."""
    cats = set(enabled_categories) if enabled_categories is not None else set(get_default_enabled_categories())
    labels: List[str] = []
    seen = set()
    for cat in ENTITY_REGISTRY:
        if cat in cats:
            for lbl in ENTITY_REGISTRY[cat].gliner_labels:
                if lbl.lower() not in seen:
                    seen.add(lbl.lower())
                    labels.append(lbl)
    return labels


def map_gliner_label(label: str) -> Optional[str]:
    """Map a GLiNER predicted label to a canonical category."""
    return GLINER_LABEL_TO_CATEGORY.get(label.strip().lower())
