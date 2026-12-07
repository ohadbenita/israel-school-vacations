# Israel School Vacations

Home Assistant integration for school vacation dates published by Israel's Ministry of Education.

[![Open in the Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=ohadbenita&repository=israel-school-vacations&category=integration)

## Sensors

- `binary_sensor.elementary_vacation`
- `binary_sensor.high_vacation`

The sensors indicate whether today is within a published school vacation for elementary/middle or upper-secondary schools. Their attributes include the school year, source URL, data status, last successful update, and `vacation_end_date`: the final date of the current vacation (inclusive), or `null` when the sensor is off.

## Setup

Install this repository through the Home Assistant Marketplace, then add **Israel School Vacations** from **Settings → Devices & services → Add integration**. No credentials are needed.

If migrating from another school-vacation integration, remove its integration entry before setting this one up. Confirm the two entity IDs above afterward so existing automations continue to point at the intended sensors.

## Official source and coverage

The integration reads the Ministry's official circulars:

- [Elementary and middle-school circular (siduri 362)](https://apps.education.gov.il/mankal/Hodaa.aspx?siduri=362)
- [Upper-secondary circular (siduri 363)](https://apps.education.gov.il/mankal/Hodaa.aspx?siduri=363)

The source publishes a new circular each school year. This release includes the 2026–2027 circulars; sensors are unavailable outside school years listed in `const.py` rather than reporting a guessed `off` state. When the Ministry publishes the next year's circulars, add their URLs and last school days there, then release an update.

The integration checks for updates daily. If a refresh fails after a successful fetch, it keeps the last schedule and reports `source_status: stale`. Vacation dates are derived from the dates in the official circular; summer vacation uses the final school day listed in the circular through August 31.

## Development

Run the same checks as CI:

```sh
pip install -r requirements_test.txt
ruff check .
ruff format --check .
python -m pytest
```

GitHub Actions also runs the HACS validation and Home Assistant hassfest checks.
