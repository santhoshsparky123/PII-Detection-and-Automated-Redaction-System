"""Programmatically generate synthetic sample documents for PrivacyShield AI Phase 1."""

from pathlib import Path
from docx import Document
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = ROOT / "samples"
SAMPLES_DIR.mkdir(parents=True, exist_ok=True)


def _write_pdf(filename: str, title: str, paragraphs: list[str]) -> None:
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(SAMPLES_DIR / filename), pagesize=A4, title=title)
    story = [Paragraph(f"<b>{escape(title)}</b>", styles["Title"]), Spacer(1, 12)]
    for p in paragraphs:
        story.append(Paragraph(escape(p).replace("\n", "<br/>"), styles["Normal"]))
        story.append(Spacer(1, 8))
    doc.build(story)


def _write_docx(filename: str, title: str, sections: list[tuple[str, str]], table_rows: list[list[str]] | None = None) -> None:
    doc = Document()
    doc.sections[0].header.paragraphs[0].text = f"CONFIDENTIAL — {title}"
    doc.add_heading(title, level=1)
    for heading, body in sections:
        if heading:
            doc.add_heading(heading, level=2)
        doc.add_paragraph(body)
    if table_rows:
        tbl = doc.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for r_i, row in enumerate(table_rows):
            for c_i, val in enumerate(row):
                tbl.cell(r_i, c_i).text = val
    doc.sections[0].footer.paragraphs[0].text = "Generated Synthetic Sample — PrivacyShield AI"
    doc.save(str(SAMPLES_DIR / filename))


def main() -> None:
    # 1. Plain text sample
    (SAMPLES_DIR / "sample_plain_text.txt").write_text(
        """My name is Arun Kumar and I live at
25 Gandhi Street, Chennai.

My date of birth is 15 June 2001.
My email is arun@example.com.
My mobile number is +91 9876543210.
My employee ID is EMP1024.
My sample PAN number is ABCDE1234F.
Product reference: 9876543210
""",
        encoding="utf-8",
    )

    # 2. Employee Record PDF
    _write_pdf(
        "sample_employee_record.pdf",
        "Employee Onboarding Record (Synthetic)",
        [
            "Employee Name: Priya Sharma\nEmployee ID: EMP2048\nDepartment: Information Security",
            "Date of Birth: 14 August 1998\nPersonal Email: priya.sharma@example.com\nContact Phone: +91 9823456789",
            "Residential Address:\n42 Anna Salai, Teynampet,\nChennai 600018",
            "Tax & Payroll Identifiers:\nPAN Number: BNZAA2318J\nIFSC Code: HDFC0001234\nBank Account: 50100234567891",
            "Repeated Reference: Contact Priya Sharma at priya.sharma@example.com for onboarding.",
            "Non-PII Order Reference: 9823456789",
        ],
    )

    # 3. Financial Document PDF
    _write_pdf(
        "sample_financial_document.pdf",
        "Customer Financial Statement (Synthetic)",
        [
            "Account Holder: Rajesh Nair\nEmail: rajesh.nair@example.org\nPhone: 9123456780",
            "Bank Account Number: 33445566778899\nIFSC Code: SBIN0004567\nUPI ID: rajesh.nair@oksbi",
            "PAN Number: ABCDE1234F",
            "Billing Address:\n18 MG Road, Indiranagar,\nBengaluru 560038",
            "Invoice Reference Number: 8877665544",
        ],
    )

    # 4. Patient Registration DOCX
    _write_docx(
        "sample_patient_registration.docx",
        "Patient Registration Form (Synthetic)",
        [
            ("Patient Details", "Full Name: Meera Krishnan\nPatient ID: PAT4091\nDate of Birth: 03 March 1995"),
            ("Contact Information", "Phone: +91 9840011223\nEmail: meera.k@example.net\nAddress: 12 Besant Nagar, Chennai 600090"),
        ],
        table_rows=[
            ["Field", "Value"],
            ["Emergency Contact", "Suresh Krishnan (+91 9840099887)"],
            ["IP Address", "192.168.10.45"],
        ],
    )

    # 5. Student Registration DOCX
    _write_docx(
        "sample_student_registration.docx",
        "Student Registration Record (Synthetic)",
        [
            ("Student Profile", "Student Name: Karthik Subramanian\nStudent ID: STU7782\nDate of Birth: 22 November 2003"),
            ("Contact", "Email: karthik.s@example.edu\nMobile: 9876501234"),
        ],
        table_rows=[
            ["Identifier", "Details"],
            ["PAN", "PQRSX5678K"],
            ["Permanent Address", "78 Nehru Nagar, Coimbatore 641014"],
        ],
    )

    print("Generated 5 synthetic sample files in", SAMPLES_DIR)


if __name__ == "__main__":
    main()
