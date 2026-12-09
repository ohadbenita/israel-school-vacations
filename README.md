# Israel School Vacations

Home Assistant integration for school vacation dates published by Israel's Ministry of Education.

[![Open in the Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=ohadbenita&repository=israel-school-vacations&category=integration)

## Sensors

- `binary_sensor.elementary_vacation`
- `binary_sensor.high_vacation`
- `binary_sensor.next_school_year_schedule_missing`
- `sensor.next_elementary_vacation`
- `sensor.next_high_school_vacation`

The two vacation sensors indicate whether today is within a published school vacation for elementary or upper-secondary schools. Their attributes include the school year, source URL, data status, last successful update, and `vacation_end_date`: the final date of the current vacation (inclusive), or `null` when the sensor is off.

The next-vacation sensors show the start date of the next vacation that has not started yet. Their `vacation_name` and `expected_end_date` attributes give its Ministry-published name and inclusive end date. Summer vacation is included, based on the last school day in the official circular.

`next_school_year_schedule_missing` turns on on the official start date of the next school year if this integration does not include complete Ministry sources for both school levels. It is off before that date while waiting for publication. This monitors missing schedule data; temporary fetch failures are reported as stale or unavailable on the vacation sensors.

## Setup

Install this repository through the Home Assistant Marketplace, then add **Israel School Vacations** from **Settings → Devices & services → Add integration**. No credentials are needed.

If migrating from another school-vacation integration, remove its integration entry before setting this one up. Confirm the vacation entity IDs above afterward so existing automations continue to point at the intended sensors.

## Official source and coverage

The integration reads the Ministry's official circulars:

- [Elementary and middle-school circular (siduri 362)](https://apps.education.gov.il/mankal/Hodaa.aspx?siduri=362)
- [Upper-secondary circular (siduri 363)](https://apps.education.gov.il/mankal/Hodaa.aspx?siduri=363)

### Choose the reader

Open **Settings → Devices & services → Israel School Vacations → Configure**. The default, **Bundled circulars**, uses the 2026–27 sources distributed with the integration. Select **Automatic Ministry discovery** to follow future publications. Select the high school's five- or six-day teaching week for years when the Ministry specifies different summer dates. Saving reloads the integration. To switch back, choose **Bundled circulars** in the same menu. Both modes use the same entities and keep separate caches.

The automatic reader checks the [Ministry topic catalog](https://apps.education.gov.il/Mankal/EtzNosim.aspx) daily. It validates both notices for a school year, including their audience, year, vacation ranges and summer boundaries, and keeps the following year's pair when published. Next-vacation sensors can look into that following year. A failed refresh keeps the last validated pair for its own year and reports it as stale. An unrecognized or incomplete first publication leaves that year's vacation sensors unavailable. The missing-schedule alert uses the published next opening when available, otherwise 1 September.

The elementary binary sensor also compares today's circular result with the [Ministry parent portal's monthly JSON](https://parents.education.gov.il/gov-education/vacations-camps-leisure/schedule/). Its `parent_portal_check` attribute reports `matches`, `differs`, `unconfirmed` (the month has no annotations), or `unavailable`. A difference may identify a separately announced closure worth checking. Both school levels continue to follow their own circulars. The portal's public calendar covers the Jewish sector without a high-school filter.

## Automation example

This creates a persistent Home Assistant notification when the next school year starts without a complete calendar source. It also checks after Home Assistant restarts, in case the date passed while HA was offline.

```yaml
alias: Alert when the next school calendar is missing
description: Notify when the next school year starts without official vacation data.
trigger:
  - platform: state
    entity_id: binary_sensor.next_school_year_schedule_missing
    to: "on"
  - platform: homeassistant
    event: start
condition:
  - condition: state
    entity_id: binary_sensor.next_school_year_schedule_missing
    state: "on"
action:
  - service: persistent_notification.create
    data:
      notification_id: israel_school_schedule_missing
      title: Israel school vacation schedule is missing
      message: >-
        The next school year has started, but this integration has no complete
        official calendar source for it. Check the Ministry circulars and update
        the integration.
mode: single
```

## Development

Run the same checks as CI:

```sh
pip install -r requirements_test.txt
ruff check .
ruff format --check .
python -m pytest
```

GitHub Actions also runs the HACS validation and Home Assistant hassfest checks.
