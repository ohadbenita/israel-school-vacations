# Discovering future Israeli school vacation schedules

Checked 9 December 2026 for the integration's Jewish elementary and upper-secondary calendars. The Ministry supplies enough information to remove the routine annual release. Use its circular catalog to discover the two annual schedules. The parent portal also has public JSON and iCalendar feeds, but the anonymous Jewish calendar does not distinguish the two school levels.

## Reproducing discovery

The [Director-General's topic tree](https://apps.education.gov.il/Mankal/EtzNosim.aspx) lists “מהלך שנת הלימודים: ימי הלמידה, החופשות ושעות הפעילות”. Expanding that topic makes the following read-only request. The page supplies the topic numbers; neither is a year or a circular ID. The Ministry also publishes the operation and its field types in the [service description](https://apps.education.gov.il/Mankal/ajaxservices.asmx?WSDL).

```sh
curl --fail --silent --show-error \
  -H 'Content-Type: application/json; charset=utf-8' \
  --data '{"nose":6,"tatNose":49}' \
  'https://apps.education.gov.il/Mankal/ajaxservices.asmx/GetHanchayotLeEtzNosim' \
  | jq -r '.d[] | [.TaarichPirsum, .Shem, .url] | @tsv'
```

Without a login or cookies this returned HTTP 200 and 16 records. Nine were annual calendars published on 30 March 2026, including separate calendars for Arab, Druze, Haredi and other institutions. The remaining notices included an election closure. Resolve each relative URL against the Ministry catalog. Select by the target year in the title, school level, sector and institutional scope, and confirm those in the notice body. Publication date or list position alone cannot select the pair. Both current pages have `ShnatLimudimChozer` set to תשפ״ו although their schedules cover תשפ״ז. A filter for the target year in that metadata field would miss them. [Elementary notice](https://apps.education.gov.il/Mankal/Hodaa.aspx?siduri=362) · [Upper-secondary notice](https://apps.education.gov.il/Mankal/Hodaa.aspx?siduri=363)

### Two publication cycles

The [catalog index](https://apps.education.gov.il/Mankal/Default.aspx) also lists bulletin issues. Their HTML contains ordinary links to the notices. I followed the issue listing to both pairs. This is an alternative discovery route and a way to retrieve historical fixtures. Older notices still load and are now marked inactive. The live topic response did not include the prior year's annual pair.

| School year | Official bulletin and notices | Last school day stated in the notices |
| --- | --- | --- |
| 2025–26 | [Bulletin 109](https://apps.education.gov.il/Mankal/Chozer.aspx?siduri=109), [elementary 344](https://apps.education.gov.il/Mankal/Hodaa.aspx?siduri=344), [upper-secondary 340](https://apps.education.gov.il/Mankal/Hodaa.aspx?siduri=340), published 1 April 2025 | Elementary 30 June 2026. Upper-secondary 18 June for a five-day school and 19 June for a six-day school. |
| 2026–27 | [Bulletin 128](https://apps.education.gov.il/Mankal/Chozer.aspx?siduri=128), [elementary 362](https://apps.education.gov.il/Mankal/Hodaa.aspx?siduri=362), [upper-secondary 363](https://apps.education.gov.il/Mankal/Hodaa.aspx?siduri=363), published 30 March 2026 | Elementary 30 June 2027. Middle and upper-secondary 20 June. Both notices announce the next opening on 1 September 2027. |

The different IDs, title wording and order across two issues rule out guessing the next ID. The older documents split digits across HTML spans. Extract dates from the student vacation table and the labeled opening/closing paragraphs, preserving which school type and teaching week a sentence refers to. Some comments even give an inconsistent Gregorian year. Validate date ranges against the target year and return-to-school dates before accepting them. The current elementary sensor's summer date applies to elementary schools; middle schools share the holiday table but have a different summer boundary.

## Parent portal feeds

The [Ministry parent portal](https://parents.education.gov.il/gov-education/vacations-camps-leisure/schedule/) offers a public Jewish-sector calendar (`migzar=2`). These requests worked without an account.

| Interface | Observed result | Suitable use |
| --- | --- | --- |
| [Upcoming closures JSON](https://parents.education.gov.il/api/data/luachChufshotBeforeLogin/GetChufshotListBeforeLogin?migzar=2) and [ICS export](https://parents.education.gov.il/api/data/luachChufshotBeforeLogin/getChufshotLegmail?migzar=2) | Six upcoming or ongoing events, through 31 August 2027. On 9 December the first event started on 9 December; the circular gives 6–12 December for Hanukkah. Summer begins 1 July, ten days after the start of upper-secondary summer vacation. | Convenient upcoming elementary events. The rolling export can truncate an ongoing vacation and gives the wrong summer state for upper-secondary students. |
| [Month view JSON](https://parents.education.gov.il/api/data/luachChufshotBeforeLogin/GetLuachChufshotDataBeforeLogin?month=12&year=2026&migzar=2) | The December grid included the full 6–12 December break. The [June grid](https://parents.education.gov.il/api/data/luachChufshotBeforeLogin/GetLuachChufshotDataBeforeLogin?month=6&year=2027&migzar=2) did not mark 21 June as a holiday. The [October 2027 grid](https://parents.education.gov.il/api/data/luachChufshotBeforeLogin/GetLuachChufshotDataBeforeLogin?month=10&year=2027&migzar=2) returned days without holiday annotations. | Cross-check known elementary dates. A successful response for a future month does not establish coverage. |

A term-time check also separates the calendars. On 4 October 2026 the public calendar had no closure flag, while the upper-secondary circular includes that Sunday in Sukkot vacation. The same monthly feed correctly marks the 27 October election closure announced separately by the Ministry. This makes it useful for detecting discrepancies. [October portal data](https://parents.education.gov.il/api/data/luachChufshotBeforeLogin/GetLuachChufshotDataBeforeLogin?month=10&year=2026&migzar=2) · [Upper-secondary circular](https://apps.education.gov.il/Mankal/Hodaa.aspx?siduri=363) · [Election circular](https://apps.education.gov.il/Mankal/Hodaa.aspx?siduri=381)

The portal offers personalized information after sign-in. This investigation covered anonymous access so the component can work for any household. Searches of the government open-data catalog for חופשות, לוח חופשות and חופשות תלמידים returned zero packages, while בתי ספר returned ten. This search found no alternative public dataset covering both school levels. [Government portal description](https://www.gov.il/he/service/portal-parents) · [Government open-data catalog query](https://data.gov.il/api/3/action/package_search?q=%D7%97%D7%95%D7%A4%D7%A9%D7%95%D7%AA)

## What automatic rollover must preserve

1. Periodically read the topic, then fetch each distinct candidate notice from the Ministry host. Cache a complete validated pair by school year with its URLs. Keep both years through the transition so an early publication cannot replace the active schedule. Recheck known URLs as well as the index to catch revisions.
2. Parse each school's final day and the next opening explicitly. If the notice gives separate five-day and six-day schedules, use the configured school week or flag the ambiguous boundary. Guessing can shift a child's summer sensor by a day. Keep the existing missing-schedule alert until both next-year schedules pass validation.
3. Treat supplemental notices separately from the annual tables. For example, [notice 381](https://apps.education.gov.il/Mankal/Hodaa.aspx?siduri=381) closed schools on 27 October 2026, and [notice 345](https://apps.education.gov.il/Mankal/Hodaa.aspx?siduri=345) changed a previously published elementary school day in 2025 to a vacation. A newly discovered clarification needs review unless its scope and date can be parsed reliably.
4. Run discovery alongside the pinned source first. Compare holiday ranges, names, summer boundaries and next opening dates for both stages using the two publication cycles above. Retain the pinned path as the rollback option. For the next cycle, missing or conflicting documents should produce unknown coverage, not a school day or a copy of last year's dates.

As of the check, the topic contained no full 2027–28 annual schedule. A normal Ministry publication can be picked up without changing the integration. This live probe and the archived bulletins establish today's discovery path. They do not establish a service availability guarantee or compatibility with future document layouts.

## Third-party alternatives (checked 8 December 2026)

| Source | What it provides | Assessment |
| --- | --- | --- |
| [Nayeret Dates API](https://nayeret.ai/developers/dates/) | Day lookup returns one `school.closed` value, reason, status, and source; there is also an [ICS school-closure feed](https://nayeret.ai/api/v1/calendar/feed/school.ics). | A live [2026-12-08 lookup](https://nayeret.ai/api/v1/calendar/day/2026-12-08) returned Hanukkah, `closed: true`, `status: official`, and the Ministry calendar URL. The [2027-09-01 lookup](https://nayeret.ai/api/v1/calendar/day/2027-09-01) returns `status: unknown`; the docs say school data currently comes from the published 2026–27 Ministry schedule. Useful as a daily cross-check for published dates, but it is not independent of the Ministry data, does not split by school stage or provide last-school-day dates, and is not a government service. |
| [Nayeret Content API](https://nayeret.ai/developers/content-api/) | Static JSON for forms, guides, letter templates, and tools. | No school-calendar endpoint, so it is not a vacation-date fallback. |
| [Netunim school vacation calendars](https://www.netunim.co.il/chinuch/chufshot) | Separate schedules by education sector and stage, with downloadable ICS; its [upper-secondary schedule](https://www.netunim.co.il/chinuch/chufshot/tichon) cites the Ministry's 2026–27 circular. | Convenient secondary cross-check and calendar feed. The current published calendar is תשפ"ז; I found no later-year schedule or publication guarantee. |
| [Hebcal holiday API](https://www.hebcal.com/api-docs/) | Future Jewish holiday dates in machine-readable formats. | Can help calculate religious holiday dates, but it cannot determine the Ministry's school vacation boundaries, special school days, or stage-specific last school days. It cannot replace the annual circular. |
