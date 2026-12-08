# Future-year school vacation data sources

Research checked on 2026-12-08 for the integration's elementary and upper-secondary schedules.

## Findings

### Official source

The Ministry's Director-General circular database is the authoritative source. Its current official-school calendars are HTML circulars: [elementary and middle schools](https://apps.education.gov.il/mankal/Hodaa.aspx?siduri=362) and [upper-secondary schools](https://apps.education.gov.il/mankal/Hodaa.aspx?siduri=363). The pages include the schedule content and school-year metadata. The [Mankal catalog](https://apps.education.gov.il/Mankal/Default.aspx) has a school-year filter and topic search, so discovery does not need to depend on knowing the next circular's numeric ID.

The Ministry's [2026–27 school-year information page](https://www.gov.il/he/pages/tashpav-qa-n) links to separate annual calendars by school stage and sector. It currently lists תשפ"ז (2026–27), not a vacation schedule for תשפ"ח (2027–28). The 2026–27 circulars state that the following school year starts on 2027-09-01, but do not provide that year's vacations or final school days. As of this research date, the next year's exact vacation dates are therefore not yet available from the official schedule.

I found no documented official JSON API or Ministry-hosted ICS feed for school vacations. The catalog and circulars are HTML, not a versioned data API. Their HTML can be parsed, but the page layout is not a documented integration contract.

### Other sources

| Source | What it provides | Assessment |
| --- | --- | --- |
| [Nayeret Dates API](https://nayeret.ai/developers/dates/) | Day lookup returns one `school.closed` value, reason, status, and source; there is also an [ICS school-closure feed](https://nayeret.ai/api/v1/calendar/feed/school.ics). | A live [2026-12-08 lookup](https://nayeret.ai/api/v1/calendar/day/2026-12-08) returned Hanukkah, `closed: true`, `status: official`, and the Ministry calendar URL. The [2027-09-01 lookup](https://nayeret.ai/api/v1/calendar/day/2027-09-01) returns `status: unknown`; the docs say school data currently comes from the published 2026–27 Ministry schedule. Useful as a daily cross-check for published dates, but it is not independent of the Ministry data, does not split by school stage or provide last-school-day dates, and is not a government service. |
| [Nayeret Content API](https://nayeret.ai/developers/content-api/) | Static JSON for forms, guides, letter templates, and tools. | No school-calendar endpoint, so it is not a vacation-date fallback. |
| [Netunim school vacation calendars](https://www.netunim.co.il/chinuch/chufshot) | Separate schedules by education sector and stage, with downloadable ICS; its [upper-secondary schedule](https://www.netunim.co.il/chinuch/chufshot/tichon) cites the Ministry's 2026–27 circular. | Convenient secondary cross-check and calendar feed. The current published calendar is תשפ"ז; I found no later-year schedule or publication guarantee. |
| [Hebcal holiday API](https://www.hebcal.com/api-docs/) | Future Jewish holiday dates in machine-readable formats. | Can help calculate religious holiday dates, but it cannot determine the Ministry's school vacation boundaries, special school days, or stage-specific last school days. It cannot replace the annual circular. |

## Recommendation

Remove the yearly circular IDs and last-day constants from released code by discovering the current-year circulars from the Ministry catalog, then parsing and validating the two official HTML schedules. The catalog supports year/topic search; the circular pages expose structured schedule content. Check periodically and refresh when a new circular appears.

Keep the year unknown until both required official schedules are found and pass validation. If the Ministry changes the HTML or only one stage's schedule is published, report the source as unavailable/stale and keep the last confirmed schedule. Do not infer vacation dates from religious holidays or carry last year's final-day values forward.

If dynamic discovery is considered too fragile for the integration, a scheduled repository check can detect the new circular and prepare a data update for review. That reduces manual searching, but packaging the new dates into the integration would still require a release. A runtime catalog reader avoids that annual release; its main risk is an unannounced Ministry HTML change, so parsing must fail closed.
