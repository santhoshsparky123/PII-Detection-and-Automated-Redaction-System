import type { CategoryInfo } from "@/types";

export interface PrivacyPreset {
  id: string;
  name: string;
  description: string;
  categories: string[] | "default" | "all";
}

export const PRIVACY_PRESETS: PrivacyPreset[] = [
  {
    id: "general",
    name: "General Privacy",
    description: "Core personal, contact, government, and financial identifiers.",
    categories: "default",
  },
  {
    id: "indian_id",
    name: "Indian Identity Documents",
    description: "Aadhaar, PAN, Passport, Voter ID, Driving License, Name, DOB, Address.",
    categories: [
      "PERSON",
      "FIRST_NAME",
      "LAST_NAME",
      "DATE_OF_BIRTH",
      "PHONE_NUMBER",
      "EMAIL",
      "ADDRESS",
      "POSTAL_CODE",
      "AADHAAR_NUMBER",
      "PAN_NUMBER",
      "PASSPORT_NUMBER",
      "VOTER_ID",
      "DRIVING_LICENSE",
    ],
  },
  {
    id: "financial",
    name: "Financial Documents",
    description: "Bank accounts, cards, IFSC, UPI IDs, PAN, and account holder details.",
    categories: [
      "PERSON",
      "EMAIL",
      "PHONE_NUMBER",
      "ADDRESS",
      "PAN_NUMBER",
      "BANK_ACCOUNT",
      "CREDIT_CARD",
      "DEBIT_CARD",
      "IFSC_CODE",
      "UPI_ID",
    ],
  },
  {
    id: "employee",
    name: "Employee Records",
    description: "HR records: Employee ID, Name, DOB, Email, Phone, PAN, Bank Account, Salary/Tax IDs.",
    categories: [
      "PERSON",
      "DATE_OF_BIRTH",
      "EMAIL",
      "PHONE_NUMBER",
      "ADDRESS",
      "EMPLOYEE_ID",
      "ORGANIZATION",
      "PAN_NUMBER",
      "AADHAAR_NUMBER",
      "BANK_ACCOUNT",
      "IFSC_CODE",
    ],
  },
  {
    id: "custom",
    name: "Custom",
    description: "Manually select specific PII categories.",
    categories: "all",
  },
];

export function resolvePresetCategories(presetId: string, allCategories: CategoryInfo[]): string[] {
  const preset = PRIVACY_PRESETS.find((p) => p.id === presetId);
  if (!preset || preset.categories === "default") {
    return allCategories.filter((c) => c.enabled_by_default).map((c) => c.category);
  }
  if (preset.categories === "all") {
    return allCategories.map((c) => c.category);
  }
  return preset.categories;
}
