"""Realistic surrogate values for each of the 18 HIPAA Safe Harbor identifiers.

Used in two places:

* the synthetic discharge summary generator, which builds documents from
  scratch, and
* the de-identification stage (`pipeline/stages/deid.py`), which replaces each
  detected identifier with a consistent realistic fake.

Every value here is fabricated from fixed name and place lists. Nothing is
drawn from a real patient record, and nothing is derived from MIMIC.

A note on realism: surrogates are deliberately *format-diverse* — phone numbers
appear as `(617) 555-0143` and `617-555-0143`, dates as `03/14/2024`,
`14-Mar-2024` and `March 14, 2024`. A de-identification system that only sees
one canonical format in testing will report a recall it cannot reproduce on
real notes.
"""

from __future__ import annotations

import random
from datetime import date, timedelta

from sihha.domain import PHICategory

# --- Source lists ----------------------------------------------------------
# Deliberately ordinary and varied. Surname diversity matters: de-identification
# models trained mostly on Anglophone names degrade badly on names they treat as
# out-of-vocabulary, and that degradation lands on real patients.

_FIRST_NAMES = [
    "Marcus", "Priya", "Elena", "Kwame", "Sofia", "Hiroshi", "Amara", "Declan",
    "Yusuf", "Ingrid", "Rosa", "Tobias", "Nadia", "Emeka", "Ligia", "Anton",
    "Fatima", "Callum", "Mei", "Rafael", "Astrid", "Omar", "Beatriz", "Jonas",
]

_LAST_NAMES = [
    "Okonkwo", "Lindqvist", "Ferreira", "Nakamura", "Abadi", "Whitfield",
    "Petrosyan", "Delacroix", "Bhattacharya", "Marchetti", "Osei", "Kowalski",
    "Rahimi", "Thornbury", "Villanueva", "Andersen", "Sarkisian", "Mwangi",
    "Castellanos", "Novotny", "Haddad", "Fitzgerald", "Zhao", "Olsen",
]

_STREETS = [
    "Brookline Avenue", "Longwood Street", "Cedar Hill Road", "Pinecrest Lane",
    "Harborview Terrace", "Millbrook Way", "Ashford Street", "Wexford Drive",
]

_CITIES = [
    ("Brookline", "MA", "02445"), ("Somerville", "MA", "02143"),
    ("Quincy", "MA", "02169"), ("Malden", "MA", "02148"),
    ("Revere", "MA", "02151"), ("Everett", "MA", "02149"),
]

_HOSPITALS = [
    "Northgate Regional Medical Center", "St. Aldwyn's Hospital",
    "Lakeshore General Hospital", "Bayside Memorial Hospital",
]

_SPECIALTIES = ["Cardiology", "Internal Medicine", "Nephrology", "Pulmonology"]


class SurrogateGenerator:
    """Seeded generator of fake PHI values.

    Seeding matters: evaluation runs must be reproducible, otherwise a recall
    change between runs cannot be attributed to a model change rather than to
    a different draw of test data.
    """

    def __init__(self, seed: int = 0) -> None:
        self._rng = random.Random(seed)

    # Each method below returns one new fake value of the kind its name says.
    # Values that look real but cannot be (555-01xx phones, never-issued SSNs,
    # documentation-only IPs) are noted where they are made. `CATEGORY_GENERATORS`
    # at the bottom of the file says which method stands in for each PHI category.

    # --- Names -------------------------------------------------------------

    def patient_name(self) -> str:
        return f"{self._rng.choice(_FIRST_NAMES)} {self._rng.choice(_LAST_NAMES)}"

    def physician_name(self) -> str:
        """Physician name *without* the title.

        "Dr." is not an identifier -- it identifies nobody -- so it must not
        sit inside a gold PHI span. Callers add the title as plain text. An
        earlier version returned "Dr. Omar Osei" as one span, which scored a
        correct detection of "Omar Osei" as a partial miss and understated
        name recall by roughly a factor of four.
        """
        return f"{self._rng.choice(_FIRST_NAMES)} {self._rng.choice(_LAST_NAMES)}"

    def hospital_name(self) -> str:
        return self._rng.choice(_HOSPITALS)

    def specialty(self) -> str:
        return self._rng.choice(_SPECIALTIES)

    # --- Geography ---------------------------------------------------------

    def street_address(self) -> str:
        return f"{self._rng.randint(1, 999)} {self._rng.choice(_STREETS)}"

    def city_state_zip(self) -> tuple[str, str, str]:
        """Return (city, state, zip) as separate values.

        They are returned separately because they are not the same thing under
        Safe Harbor. Identifier (B) restricts "geographic subdivisions smaller
        than a State" -- city and ZIP are restricted, the state is explicitly
        permitted to remain. Annotating "Quincy, MA 02169" as one PHI span
        would require a de-identifier to redact the state to score a hit, and
        would penalise correct behaviour.
        """
        city, state, zip_code = self._rng.choice(_CITIES)
        return city, state, zip_code

    def city(self) -> str:
        return self._rng.choice(_CITIES)[0]

    # --- Dates -------------------------------------------------------------

    def clinical_date(self) -> tuple[str, date]:
        """Return a formatted date string plus the underlying date.

        The caller needs the `date` object to keep admission/discharge ordering
        coherent; the string is what lands in the note.
        """
        actual = date(2024, 1, 1) + timedelta(days=self._rng.randint(0, 364))
        return self.format_date(actual), actual

    def format_date(self, d: date) -> str:
        """`d` written in one of four common formats, picked at random."""
        style = self._rng.randint(0, 3)
        if style == 0:
            return d.strftime("%m/%d/%Y")
        if style == 1:
            return d.strftime("%d-%b-%Y")
        if style == 2:
            return d.strftime("%B %d, %Y").replace(" 0", " ")
        return d.strftime("%Y-%m-%d")

    # --- Contact -----------------------------------------------------------

    def phone(self) -> str:
        # 555-01xx is the reserved fictional range.
        area = self._rng.choice([617, 508, 781, 978])
        last = self._rng.randint(100, 199)
        return (
            f"({area}) 555-0{last}" if self._rng.random() < 0.5 else f"{area}-555-0{last}"
        )

    def fax(self) -> str:
        return f"{self._rng.choice([617, 508, 781])}-555-0{self._rng.randint(200, 299)}"

    def email(self) -> str:
        first = self._rng.choice(_FIRST_NAMES).lower()
        last = self._rng.choice(_LAST_NAMES).lower()
        return f"{first}.{last}@example-health.org"

    def url(self) -> str:
        return f"https://portal.example-health.org/patient/{self._rng.randint(10000, 99999)}"

    def ip_address(self) -> str:
        # 198.51.100.0/24 is reserved for documentation (RFC 5737).
        return f"198.51.100.{self._rng.randint(1, 254)}"

    # --- Identifiers -------------------------------------------------------

    def ssn(self) -> str:
        # 900-999 area numbers are never issued by the SSA.
        area = f"9{self._rng.randint(10, 99)}"
        return f"{area}-{self._rng.randint(10, 99)}-{self._rng.randint(1000, 9999)}"

    def mrn(self) -> str:
        return str(self._rng.randint(1000000, 9999999))

    def health_plan_id(self) -> str:
        return f"{self._rng.choice(['HP', 'BC', 'UH'])}{self._rng.randint(100000000, 999999999)}"

    def account_number(self) -> str:
        return f"ACCT-{self._rng.randint(1000000, 9999999)}"

    def license_number(self) -> str:
        return f"{self._rng.choice(['MA', 'NY', 'CT'])}-{self._rng.randint(100000, 999999)}"

    def vehicle_id(self) -> str:
        plate = "".join(self._rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") for _ in range(3))
        return f"{plate}-{self._rng.randint(1000, 9999)}"

    def device_id(self) -> str:
        return f"SN{self._rng.randint(100000000, 999999999)}"

    def biometric_reference(self) -> str:
        """The biometric identifier term only, not the prose around it.

        "fingerprint" is the identifier; "on file in the patient portal" is
        narrative. Annotating the whole clause as PHI would demand the system
        redact ordinary prose to score a hit.
        """
        return self._rng.choice(["fingerprint", "retinal scan", "iris scan", "voice print"])

    def photo_reference(self) -> str:
        return self._rng.choice(
            ["full-face photograph", "clinical photograph", "facial photograph"]
        )

    def other_unique_id(self) -> str:
        return f"STUDY-{self._rng.choice('ABCDEF')}{self._rng.randint(10000, 99999)}"

    def age(self) -> tuple[str, int]:
        """Return an age string and its integer value.

        Ages over 89 are themselves an identifier under Safe Harbor (all such
        ages must be aggregated into a single 90+ category), so the generator
        produces them at a meaningful rate rather than as a rare edge case.
        """
        if self._rng.random() < 0.12:
            years = self._rng.randint(90, 102)
        else:
            years = self._rng.randint(28, 89)
        return f"{years}-year-old", years


# Which surrogate method backs each PHI category. The de-identification stage
# (`pipeline/stages/deid.py`) calls the named method to replace an identifier;
# dates and places it handles itself.
CATEGORY_GENERATORS: dict[PHICategory, str] = {
    PHICategory.NAME: "patient_name",
    PHICategory.GEOGRAPHIC: "street_address",
    PHICategory.DATE: "format_date",
    PHICategory.PHONE: "phone",
    PHICategory.FAX: "fax",
    PHICategory.EMAIL: "email",
    PHICategory.SSN: "ssn",
    PHICategory.MRN: "mrn",
    PHICategory.HEALTH_PLAN_ID: "health_plan_id",
    PHICategory.ACCOUNT: "account_number",
    PHICategory.LICENSE: "license_number",
    PHICategory.VEHICLE_ID: "vehicle_id",
    PHICategory.DEVICE_ID: "device_id",
    PHICategory.URL: "url",
    PHICategory.IP_ADDRESS: "ip_address",
    PHICategory.BIOMETRIC: "biometric_reference",
    PHICategory.FACE_PHOTO: "photo_reference",
    PHICategory.OTHER_UNIQUE_ID: "other_unique_id",
}
