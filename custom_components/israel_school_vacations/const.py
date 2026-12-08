"""Constants for Israel School Vacations."""

from datetime import date

DOMAIN = "israel_school_vacations"
UPDATE_INTERVAL_HOURS = 24

# Ministry notice IDs are published annually; these cover the 2026-2027 school year.
SCHOOL_YEAR_SOURCES = {
    2026: {
        "elementary": "https://apps.education.gov.il/mankal/Hodaa.aspx?siduri=362",
        "high": "https://apps.education.gov.il/mankal/Hodaa.aspx?siduri=363",
        "elementary_last_day": date(2027, 6, 30),
        "high_last_day": date(2027, 6, 20),
        "next_school_year_start": date(2027, 9, 1),
    }
}
