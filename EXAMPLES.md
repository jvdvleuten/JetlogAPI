# Import Examples

Copy-paste examples for both import flows. Every payload below is valid for
both the **External Partner API** and as a `jetlog://import?data=…` deeplink
(hence *deeplink-safe* on every heading — the two flows' requirements are
listed just below if you're wondering what that guarantees). Each request
example ends with a clickable **▶ Open this example in Jetlog** line that
carries the same encoded payload — click it to try the import live. Opening
one requires the Jetlog app; without it the link falls back to an explanation
page instead of failing silently. The response shapes under "Reading the API
response" further down have no link — there's nothing to open, they're what
the server sends back.

One rule catches most mistakes:

- A **deeplink** entry needs `flight_number` **or** `registration`. An **API**
  entry needs `from` **and** `to`.

Everything else — the top-level `people` key, an entry's `type`, and the
takeoffs/landings shape — is optional/defaulted/tolerated the same way by both
flows; see the README's schema table for specifics.

Times are `HH:MM` zulu relative to `date`. Dates are strictly `YYYY-MM-DD` —
`01-03-2026` is rejected by both flows.

The curl calls send the payload to the token route, `https://jetlog.app/api/partner/v1/import`, and expect an access token the pilot approved in `$ACCESS_TOKEN`. How a partner gets that token is in [GETTING_STARTED.md](GETTING_STARTED.md). The deprecated key route, `/external/v1/import`, takes the same payloads.

---

### Minimal flight (deeplink-safe)

The smallest payload that satisfies both flows: identity for the deeplink, route for the API.

```json
{
  "entries": [
    {
      "type": "flight",
      "date": "2026-08-14",
      "flight_number": "KL1023",
      "from": "EHAM",
      "to": "EGLL"
    }
  ],
  "people": []
}
```

```sh
curl -X POST https://jetlog.app/api/partner/v1/import \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"entries":[{"type":"flight","date":"2026-08-14","flight_number":"KL1023","from":"EHAM","to":"EGLL"}],"people":[]}'
```

[▶ Open this example in Jetlog](https://jetlog.app/import?data=%7B%22entries%22%3A%5B%7B%22type%22%3A%22flight%22%2C%22date%22%3A%222026-08-14%22%2C%22flight_number%22%3A%22KL1023%22%2C%22from%22%3A%22EHAM%22%2C%22to%22%3A%22EGLL%22%7D%5D%2C%22people%22%3A%5B%5D%7D)

### Every supported field (deeplink-safe)

All entry fields both flows accept, including the planned times, remarks, approaches, go-arounds, passengers and fuel. (`update_flight_data` is shown explicitly here; omitting it would infer the same `false` on both flows, because the payload carries actual times — see the field table in the README.)

```json
{
  "entries": [
    {
      "type": "flight",
      "date": "2026-08-14",
      "flight_number": "KL1023",
      "scheduled_off_blocks": "14:00",
      "scheduled_on_blocks": "15:10",
      "registration": "PH-BXD",
      "from": "EHAM",
      "to": "EGLL",
      "off_blocks": "14:08",
      "airborne": "14:28",
      "touchdown": "14:55",
      "on_blocks": "15:05",
      "takeoffs_and_landings": {
        "takeoffs": 1,
        "landings": 1
      },
      "approaches": [
        {
          "type": "ils_cat2",
          "count": 1
        }
      ],
      "go_arounds": 0,
      "passengers_on_board": 178,
      "fuel_planned": 8400,
      "fuel_used": 7950,
      "remarks": "Line check. CAT II approach.",
      "update_flight_data": false,
      "people": [
        {
          "ref_id": "SELF",
          "role": "PIC"
        }
      ]
    }
  ],
  "people": []
}
```

```sh
curl -X POST https://jetlog.app/api/partner/v1/import \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"entries":[{"type":"flight","date":"2026-08-14","flight_number":"KL1023","scheduled_off_blocks":"14:00","scheduled_on_blocks":"15:10","registration":"PH-BXD","from":"EHAM","to":"EGLL","off_blocks":"14:08","airborne":"14:28","touchdown":"14:55","on_blocks":"15:05","takeoffs_and_landings":{"takeoffs":1,"landings":1},"approaches":[{"type":"ils_cat2","count":1}],"go_arounds":0,"passengers_on_board":178,"fuel_planned":8400,"fuel_used":7950,"remarks":"Line check. CAT II approach.","update_flight_data":false,"people":[{"ref_id":"SELF","role":"PIC"}]}],"people":[]}'
```

[▶ Open this example in Jetlog](https://jetlog.app/import?data=%7B%22entries%22%3A%5B%7B%22type%22%3A%22flight%22%2C%22date%22%3A%222026-08-14%22%2C%22flight_number%22%3A%22KL1023%22%2C%22scheduled_off_blocks%22%3A%2214%3A00%22%2C%22scheduled_on_blocks%22%3A%2215%3A10%22%2C%22registration%22%3A%22PH-BXD%22%2C%22from%22%3A%22EHAM%22%2C%22to%22%3A%22EGLL%22%2C%22off_blocks%22%3A%2214%3A08%22%2C%22airborne%22%3A%2214%3A28%22%2C%22touchdown%22%3A%2214%3A55%22%2C%22on_blocks%22%3A%2215%3A05%22%2C%22takeoffs_and_landings%22%3A%7B%22takeoffs%22%3A1%2C%22landings%22%3A1%7D%2C%22approaches%22%3A%5B%7B%22type%22%3A%22ils_cat2%22%2C%22count%22%3A1%7D%5D%2C%22go_arounds%22%3A0%2C%22passengers_on_board%22%3A178%2C%22fuel_planned%22%3A8400%2C%22fuel_used%22%3A7950%2C%22remarks%22%3A%22Line%20check.%20CAT%20II%20approach.%22%2C%22update_flight_data%22%3Afalse%2C%22people%22%3A%5B%7B%22ref_id%22%3A%22SELF%22%2C%22role%22%3A%22PIC%22%7D%5D%7D%5D%2C%22people%22%3A%5B%5D%7D)

### Flight with crew (deeplink-safe)

`ref_id` links the crew list to the people list and is not stored. `SELF` is you and needs no people entry.

```json
{
  "entries": [
    {
      "type": "flight",
      "date": "2026-08-15",
      "flight_number": "KL1024",
      "from": "EGLL",
      "to": "EHAM",
      "people": [
        {
          "ref_id": "SELF",
          "role": "PIC"
        },
        {
          "ref_id": "FO1",
          "role": "FO"
        },
        {
          "ref_id": "CA1",
          "role": "Purser"
        }
      ]
    }
  ],
  "people": [
    {
      "ref_id": "FO1",
      "first_name": "Fantas",
      "last_name": "Tico",
      "default_role": "FO",
      "employee_number": "00923"
    },
    {
      "ref_id": "CA1",
      "first_name": "Sally",
      "last_name": "Skyway",
      "default_role": "Purser",
      "employee_number": "01556"
    }
  ]
}
```

```sh
curl -X POST https://jetlog.app/api/partner/v1/import \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"entries":[{"type":"flight","date":"2026-08-15","flight_number":"KL1024","from":"EGLL","to":"EHAM","people":[{"ref_id":"SELF","role":"PIC"},{"ref_id":"FO1","role":"FO"},{"ref_id":"CA1","role":"Purser"}]}],"people":[{"ref_id":"FO1","first_name":"Fantas","last_name":"Tico","default_role":"FO","employee_number":"00923"},{"ref_id":"CA1","first_name":"Sally","last_name":"Skyway","default_role":"Purser","employee_number":"01556"}]}'
```

[▶ Open this example in Jetlog](https://jetlog.app/import?data=%7B%22entries%22%3A%5B%7B%22type%22%3A%22flight%22%2C%22date%22%3A%222026-08-15%22%2C%22flight_number%22%3A%22KL1024%22%2C%22from%22%3A%22EGLL%22%2C%22to%22%3A%22EHAM%22%2C%22people%22%3A%5B%7B%22ref_id%22%3A%22SELF%22%2C%22role%22%3A%22PIC%22%7D%2C%7B%22ref_id%22%3A%22FO1%22%2C%22role%22%3A%22FO%22%7D%2C%7B%22ref_id%22%3A%22CA1%22%2C%22role%22%3A%22Purser%22%7D%5D%7D%5D%2C%22people%22%3A%5B%7B%22ref_id%22%3A%22FO1%22%2C%22first_name%22%3A%22Fantas%22%2C%22last_name%22%3A%22Tico%22%2C%22default_role%22%3A%22FO%22%2C%22employee_number%22%3A%2200923%22%7D%2C%7B%22ref_id%22%3A%22CA1%22%2C%22first_name%22%3A%22Sally%22%2C%22last_name%22%3A%22Skyway%22%2C%22default_role%22%3A%22Purser%22%2C%22employee_number%22%3A%2201556%22%7D%5D%7D)

### Several flights in one call (deeplink-safe)

Entries are independent: one bad row is reported separately rather than losing the good ones (the API returns it under `skipped`). The token route accepts at most 200 entries and 1000 people per request.

```json
{
  "entries": [
    {
      "type": "flight",
      "date": "2026-08-16",
      "flight_number": "KL1601",
      "from": "EHAM",
      "to": "LEMD",
      "off_blocks": "07:05",
      "on_blocks": "09:40"
    },
    {
      "type": "flight",
      "date": "2026-08-16",
      "flight_number": "KL1602",
      "from": "LEMD",
      "to": "EHAM",
      "off_blocks": "10:25",
      "on_blocks": "13:00"
    }
  ],
  "people": []
}
```

```sh
curl -X POST https://jetlog.app/api/partner/v1/import \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"entries":[{"type":"flight","date":"2026-08-16","flight_number":"KL1601","from":"EHAM","to":"LEMD","off_blocks":"07:05","on_blocks":"09:40"},{"type":"flight","date":"2026-08-16","flight_number":"KL1602","from":"LEMD","to":"EHAM","off_blocks":"10:25","on_blocks":"13:00"}],"people":[]}'
```

[▶ Open this example in Jetlog](https://jetlog.app/import?data=%7B%22entries%22%3A%5B%7B%22type%22%3A%22flight%22%2C%22date%22%3A%222026-08-16%22%2C%22flight_number%22%3A%22KL1601%22%2C%22from%22%3A%22EHAM%22%2C%22to%22%3A%22LEMD%22%2C%22off_blocks%22%3A%2207%3A05%22%2C%22on_blocks%22%3A%2209%3A40%22%7D%2C%7B%22type%22%3A%22flight%22%2C%22date%22%3A%222026-08-16%22%2C%22flight_number%22%3A%22KL1602%22%2C%22from%22%3A%22LEMD%22%2C%22to%22%3A%22EHAM%22%2C%22off_blocks%22%3A%2210%3A25%22%2C%22on_blocks%22%3A%2213%3A00%22%7D%5D%2C%22people%22%3A%5B%5D%7D)

### Adding remarks to a flight you already imported (deeplink-safe)

Re-send the same identity with remarks. The API stores remarks only on the entry it created, so this adds them if it created the flight and left them blank. In the app the import preview shows the change and offers **Replace / Add** when the entry already has remarks.

```json
{
  "entries": [
    {
      "type": "flight",
      "date": "2026-08-14",
      "flight_number": "KL1023",
      "from": "EHAM",
      "to": "EGLL",
      "remarks": "Diverted to EGKK for weather."
    }
  ],
  "people": []
}
```

```sh
curl -X POST https://jetlog.app/api/partner/v1/import \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"entries":[{"type":"flight","date":"2026-08-14","flight_number":"KL1023","from":"EHAM","to":"EGLL","remarks":"Diverted to EGKK for weather."}],"people":[]}'
```

[▶ Open this example in Jetlog](https://jetlog.app/import?data=%7B%22entries%22%3A%5B%7B%22type%22%3A%22flight%22%2C%22date%22%3A%222026-08-14%22%2C%22flight_number%22%3A%22KL1023%22%2C%22from%22%3A%22EHAM%22%2C%22to%22%3A%22EGLL%22%2C%22remarks%22%3A%22Diverted%20to%20EGKK%20for%20weather.%22%7D%5D%2C%22people%22%3A%5B%5D%7D)

### Clearing a value you already imported (deeplink-safe)

Re-send the same identity with a field set to explicit `null` to clear it — the one case where `null` isn't the same as leaving the key out (see the README's ["What a JSON `null` means depends on the field"](README.md#what-a-json-null-means-depends-on-the-field)). Fifteen fields work this way: `off_blocks`, `airborne`, `touchdown`, `on_blocks`, `registration`, `takeoffs_and_landings`, `approaches`, `via_stops`, `go_arounds`, `passengers_on_board`, `fuel_planned`, `fuel_used`, `cargo_on_board`, `actual_from`, `actual_to` — though the last two only clear on the External Partner API; on the deeplink a `null` there is treated as omitted instead, same as `scheduled_off_blocks`/`scheduled_on_blocks`. `scheduled_off_blocks`/`scheduled_on_blocks` themselves are never clearable on either flow — scheduled times are managed by Jetlog's flight tracking, so they can't be cleared by an import.

Given an entry already imported with `"off_blocks": "07:05"`, this clears it:

```json
{
  "entries": [
    {
      "type": "flight",
      "date": "2026-08-16",
      "flight_number": "KL1601",
      "from": "EHAM",
      "to": "LEMD",
      "off_blocks": null
    }
  ],
  "people": []
}
```

Expected result: the matched entry's `off_blocks` clears to empty; every other stored field (e.g. `on_blocks`) is untouched. On the API this syncs to other devices like any edit, and only ever lands on an entry this same partner imported. In the app, the deeplink's import preview shows the change as `"07:05" → "(empty)"` before anything is written.

```sh
curl -X POST https://jetlog.app/api/partner/v1/import \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"entries":[{"type":"flight","date":"2026-08-16","flight_number":"KL1601","from":"EHAM","to":"LEMD","off_blocks":null}],"people":[]}'
```

[▶ Open this example in Jetlog](https://jetlog.app/import?data=%7B%22entries%22%3A%5B%7B%22type%22%3A%22flight%22%2C%22date%22%3A%222026-08-16%22%2C%22flight_number%22%3A%22KL1601%22%2C%22from%22%3A%22EHAM%22%2C%22to%22%3A%22LEMD%22%2C%22off_blocks%22%3Anull%7D%5D%2C%22people%22%3A%5B%5D%7D)

### Deleting a flight you imported (deeplink-safe)

Only ever affects an entry this caller created. Send `"is_deleted": false` with the same identity to restore it. On the API, a row with `"is_deleted": true` that matches no flight this caller added is skipped as `unknown` and nothing is written. The answer is the same when the pilot has that flight from another source.

```json
{
  "entries": [
    {
      "type": "flight",
      "date": "2026-08-14",
      "flight_number": "KL1023",
      "from": "EHAM",
      "to": "EGLL",
      "is_deleted": true
    }
  ],
  "people": []
}
```

```sh
curl -X POST https://jetlog.app/api/partner/v1/import \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"entries":[{"type":"flight","date":"2026-08-14","flight_number":"KL1023","from":"EHAM","to":"EGLL","is_deleted":true}],"people":[]}'
```

[▶ Open this example in Jetlog](https://jetlog.app/import?data=%7B%22entries%22%3A%5B%7B%22type%22%3A%22flight%22%2C%22date%22%3A%222026-08-14%22%2C%22flight_number%22%3A%22KL1023%22%2C%22from%22%3A%22EHAM%22%2C%22to%22%3A%22EGLL%22%2C%22is_deleted%22%3Atrue%7D%5D%2C%22people%22%3A%5B%5D%7D)

### Day/night takeoffs and landings (deeplink-safe)

Both flows accept the split shape, in addition to the plain `{"takeoffs": n, "landings": n}` counts shown earlier — send whichever matches how you track landings.

The `"type"` key inside `takeoffs_and_landings` is optional, and both flows resolve it the same way: an explicit `"type"` (e.g. `"manual"`) is honored and short-circuits inference. When it's absent, both flows infer instead — checking the plain `takeoffs`/`landings` counts first, and only falling back to the day/night counts if those aren't present. An empty `takeoffs_and_landings: {}` is ignored silently either way: no error, no counts recorded. An explicit `"type"` that isn't `"auto"` or `"manual"` is rejected — the API skips the whole row as `"invalid_field"`, while the deeplink imports the entry, drops just the counts, and flags the invalid type as a per-row error in the import preview (see the flow-differences table in the README).

```json
{
  "entries": [
    {
      "type": "flight",
      "date": "2026-08-17",
      "flight_number": "KL1701",
      "from": "EHAM",
      "to": "LTFM",
      "takeoffs_and_landings": {
        "type": "manual",
        "takeoffs_day": 1,
        "takeoffs_night": 0,
        "landings_day": 0,
        "landings_night": 1
      }
    }
  ],
  "people": []
}
```

```sh
curl -X POST https://jetlog.app/api/partner/v1/import \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"entries":[{"type":"flight","date":"2026-08-17","flight_number":"KL1701","from":"EHAM","to":"LTFM","takeoffs_and_landings":{"type":"manual","takeoffs_day":1,"takeoffs_night":0,"landings_day":0,"landings_night":1}}],"people":[]}'
```

[▶ Open this example in Jetlog](https://jetlog.app/import?data=%7B%22entries%22%3A%5B%7B%22type%22%3A%22flight%22%2C%22date%22%3A%222026-08-17%22%2C%22flight_number%22%3A%22KL1701%22%2C%22from%22%3A%22EHAM%22%2C%22to%22%3A%22LTFM%22%2C%22takeoffs_and_landings%22%3A%7B%22type%22%3A%22manual%22%2C%22takeoffs_day%22%3A1%2C%22takeoffs_night%22%3A0%2C%22landings_day%22%3A0%2C%22landings_night%22%3A1%7D%7D%5D%2C%22people%22%3A%5B%5D%7D)

### Approaches, go-arounds, passengers and fuel (deeplink-safe)

Typed approach counts, go-arounds, passengers on board and fuel figures. `approaches` is a list of `{"type": ..., "count": n}` objects — `count` is 1 or more, and `type` is one of `ils_cat1`, `ils_cat2`, `ils_cat3`, `gls`, `rnp`, `rnp_ar`, `loc`, `vor`, `ndb`, `visual`, `circling`, `par`. Fuel is always kilograms; the app shows fuel in the pilot's preferred unit. All five fields clear with an explicit `null`, like `off_blocks`. An approaches item with an unrecognised `type` (or a count below 1) is handled differently per flow — see "Where the two flows differ" in the README.

```json
{
  "entries": [
    {
      "type": "flight",
      "date": "2026-08-15",
      "flight_number": "KL1613",
      "from": "EHAM",
      "to": "LPPT",
      "approaches": [
        {
          "type": "ils_cat1",
          "count": 2
        },
        {
          "type": "rnp",
          "count": 1
        }
      ],
      "go_arounds": 1,
      "passengers_on_board": 178,
      "fuel_planned": 8400,
      "fuel_used": 7950
    }
  ],
  "people": []
}
```

```sh
curl -X POST https://jetlog.app/api/partner/v1/import \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"entries":[{"type":"flight","date":"2026-08-15","flight_number":"KL1613","from":"EHAM","to":"LPPT","approaches":[{"type":"ils_cat1","count":2},{"type":"rnp","count":1}],"go_arounds":1,"passengers_on_board":178,"fuel_planned":8400,"fuel_used":7950}],"people":[]}'
```

[▶ Open this example in Jetlog](https://jetlog.app/import?data=%7B%22entries%22%3A%5B%7B%22type%22%3A%22flight%22%2C%22date%22%3A%222026-08-15%22%2C%22flight_number%22%3A%22KL1613%22%2C%22from%22%3A%22EHAM%22%2C%22to%22%3A%22LPPT%22%2C%22approaches%22%3A%5B%7B%22type%22%3A%22ils_cat1%22%2C%22count%22%3A2%7D%2C%7B%22type%22%3A%22rnp%22%2C%22count%22%3A1%7D%5D%2C%22go_arounds%22%3A1%2C%22passengers_on_board%22%3A178%2C%22fuel_planned%22%3A8400%2C%22fuel_used%22%3A7950%7D%5D%2C%22people%22%3A%5B%5D%7D)

### IATA codes (deeplink-safe)

Three-letter codes are converted when recognised, so this stores `EHAM` → `WMKK`:

```json
{"entries":[{"type":"flight","date":"2026-08-18","flight_number":"KL809","from":"AMS","to":"KUL"}],"people":[]}
```

```sh
curl -X POST https://jetlog.app/api/partner/v1/import \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"entries":[{"type":"flight","date":"2026-08-18","flight_number":"KL809","from":"AMS","to":"KUL"}],"people":[]}'
```

[▶ Open this example in Jetlog](https://jetlog.app/import?data=%7B%22entries%22%3A%5B%7B%22type%22%3A%22flight%22%2C%22date%22%3A%222026-08-18%22%2C%22flight_number%22%3A%22KL809%22%2C%22from%22%3A%22AMS%22%2C%22to%22%3A%22KUL%22%7D%5D%2C%22people%22%3A%5B%5D%7D)

An unrecognised three-letter code is stored verbatim, with no error — check the
result if you rely on the conversion.

### Recording a diversion (deeplink-safe)

A flight planned to one airport that actually landed at another. `to` stays
the plan; `actual_to` holds the airport actually flown to, and is only
consulted while `update_flight_data` is `false` — set explicitly here, since
no actual time is supplied to infer it.

```json
{
  "entries": [
    {
      "type": "flight",
      "date": "2026-08-20",
      "flight_number": "KL1055",
      "from": "EHAM",
      "to": "EGLL",
      "actual_to": "EGKK",
      "update_flight_data": false
    }
  ],
  "people": []
}
```

```sh
curl -X POST https://jetlog.app/api/partner/v1/import \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"entries":[{"type":"flight","date":"2026-08-20","flight_number":"KL1055","from":"EHAM","to":"EGLL","actual_to":"EGKK","update_flight_data":false}],"people":[]}'
```

[▶ Open this example in Jetlog](https://jetlog.app/import?data=%7B%22entries%22%3A%5B%7B%22type%22%3A%22flight%22%2C%22date%22%3A%222026-08-20%22%2C%22flight_number%22%3A%22KL1055%22%2C%22from%22%3A%22EHAM%22%2C%22to%22%3A%22EGLL%22%2C%22actual_to%22%3A%22EGKK%22%2C%22update_flight_data%22%3Afalse%7D%5D%2C%22people%22%3A%5B%5D%7D)

### A simulator session

An entry with `"type": "fstd"` is a simulator session. It needs `date`,
`start_time` and `end_time`, and takes only simulator roles (here `FSTD_TRN`,
the pilot as trainee). The response is the same as for a flight.

```json
{
  "entries": [
    {
      "type": "fstd",
      "date": "2026-08-22",
      "start_time": "09:00",
      "end_time": "13:00",
      "session_type": "LPC",
      "fstd_id": "NL-250",
      "fstd_takeoffs": 4,
      "fstd_landings": 4,
      "approaches": [{"type": "ils_cat1", "count": 3}],
      "go_arounds": 1,
      "is_completed": true,
      "people": [{"ref_id": "SELF", "role": "FSTD_TRN"}]
    }
  ],
  "people": []
}
```

```sh
curl -X POST https://jetlog.app/api/partner/v1/import \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"entries":[{"type":"fstd","date":"2026-08-22","start_time":"09:00","end_time":"13:00","session_type":"LPC","fstd_id":"NL-250","fstd_takeoffs":4,"fstd_landings":4,"approaches":[{"type":"ils_cat1","count":3}],"go_arounds":1,"is_completed":true,"people":[{"ref_id":"SELF","role":"FSTD_TRN"}]}],"people":[]}'
```

```json
{"data": "OK", "skipped": []}
```

---

## Reading the API response

```json
{"data": "OK", "skipped": []}
```

`skipped` lists rows that were accepted but not written:

```json
{"data": "OK", "skipped": [
  {"date": "2026-08-14", "flight_number": "KL1023", "from": "EHAM", "to": "EGLL", "reason": "duplicate"},
  {"date": "2026-08-15", "flight_number": "KL2000", "reason": "missing_route"},
  {"date": "2026-08-16", "flight_number": "SIM1", "type": "helicopter", "reason": "unsupported_type"},
  {"date": "2026-08-17", "flight_number": "KL1701", "from": "EHAM", "to": "LTFM", "reason": "duplicate_in_payload"},
  {"date": "2026-08-20", "flight_number": "KL2001", "from": "EHAM", "to": "EDDF", "reason": "deleted"},
  {"date": "2026-08-21", "flight_number": "KL2002", "from": "EHAM", "to": "LFPG", "reason": "unknown"},
  {"date": "2026-08-18", "flight_number": "KL1801", "reason": "invalid_field", "fields": ["off_blocks"]},
  {"date": "2026-08-19", "flight_number": "KL1802", "reason": "invalid_field", "fields": ["takeoffs_and_landings.landings"]}
]}
```

- `duplicate` — the flight already exists from another source (the app, a roster
  import, another partner). Those are never modified. A row with
  `"is_deleted": true` is answered as `unknown` instead.
- `missing_route` — `from`/`to` were absent, which the API requires.
- `unsupported_type` — `type` was neither `"flight"` nor `"fstd"`. Carries
  `type` as well, and nothing is stored for that row.
- `missing_session_times` — a simulator session lacked `date`, `start_time` or
  `end_time`. Skips of simulator sessions carry `date`, `type` (`"fstd"`),
  `start_time` and the `reason`, in place of the flight fields.
- `duplicate_in_payload` — this same `(date, flight_number, from, to)` identity
  appeared more than once in this request; the **last** occurrence was
  imported and the earlier one(s) are reported this way.
- `deleted` — a same-source entry with this identity exists but is
  soft-deleted, and this row said nothing about `is_deleted`. Send
  `is_deleted: false` with the same identity to restore it instead of
  resending the row as-is.
- `unknown`: the row had `"is_deleted": true` and matches no flight this caller
  added. Nothing is written, and the answer is the same whether or not the pilot
  has that flight from another source.
- `invalid_field` — the row failed the same field-level validation a direct
  write would (an unparsable time, an incomplete `takeoffs_and_landings`
  pair, ...); `fields` names what failed. Only this row is skipped, the rest
  of the batch still imports. A field inside an embedded object is dotted —
  `"takeoffs_and_landings.landings"`, not just `"landings"`.

A soft-deleted entry doesn't lock out a re-import forever, either: it only
reserves the identity for *its own* source. If a flight you deleted is
re-imported by a different source (the app itself, a roster import, another
partner), that import creates a new, live row alongside your deleted one
rather than reviving or merging into it.

An entry can import successfully and still be worth a second look: a
`"warnings"` array rides alongside (never instead of) `skipped` whenever
there's something to flag —

```json
{"data": "OK", "skipped": [], "warnings": [
  {"date": "2026-08-19", "flight_number": "KL1901", "ref_id": "GHOST", "reason": "unresolved_person_ref"}
]}
```

- `unresolved_person_ref` — a crew member's `ref_id` didn't resolve to a known
  person. The flight still imports, just without that crew member.

Rows are independent: a skipped row does not stop the rest of the payload from
importing, so always read `skipped` (and `warnings`) rather than assuming a 200
means every row landed exactly as sent. A malformed request that cannot be
processed at all returns a non-200 with `{"error": "…"}` — always a short,
stable string, never raw internal error details or an internal id. That non-200 does **not**
guarantee nothing was written, though: `people` and `entries` are committed in
separate transactions, people first, so a batch that later fails while
processing `entries` can still leave newly-created `people` rows behind. It's
safe to resend the same payload — those people will match on the retry
instead of being duplicated.

The errors that come from authentication and limits on the token route (`401`,
`403`, `413` and `429`) are listed in [GETTING_STARTED.md](GETTING_STARTED.md#errors-on-the-token-route).

---

## Building a deeplink yourself

The custom scheme and the public HTTPS launcher accept the same `data`
parameter — a URL-encoded JSON string — and drive the same import flow:
`jetlog://import?data=<encoded>` opens the app directly; the parts of this
repo meant to be clicked (web pages, this README) use
`https://jetlog.app/import?data=<encoded>` instead, because a custom scheme
like `jetlog://` isn't clickable from a browser or a rendered Markdown page.
The app parses `?data=` the same way regardless of which one opened it.

**The encoding contract, precisely:**
- Encode the JSON **once**, with `encodeURIComponent` semantics (percent-encode
  everything outside the unreserved set; Python's `urllib.parse.quote(...,
  safe="")` below is a stricter superset of that and decodes identically). Do
  this once — never encode it a second time before appending it to the URL.
- Every consumer decodes it **exactly once**, percent-only. A literal `%` or
  `+` in a field's text (e.g. `"remarks": "climb 100% N1 a+b"`) is safe and
  round-trips exactly: percent-decoding never treats `+` as a space (that's
  a form-encoding rule, not a URL-encoding one, and nothing in this flow
  applies it), and a literal `%` only survives because it was itself
  percent-encoded to `%25` going in.
- If the URL ends up with more than one `data=` parameter, the **first** one
  wins; any later `data=` is ignored.

Get this wrong — decode twice, or apply `+`-to-space mapping — and a payload
containing a literal `%` or `+` (a common thing to type in `remarks`) silently
corrupts instead of failing loudly, which is why both the app and this repo's
validator treat it as a hard contract rather than an implementation detail.

```sh
python3 -c '
import json, urllib.parse
payload = {"entries": [{"type": "flight", "date": "2026-08-14", "flight_number": "KL1023",
                        "from": "EHAM", "to": "EGLL"}], "people": []}
encoded = urllib.parse.quote(json.dumps(payload, separators=(",", ":")), safe="")
print("jetlog://import?data=" + encoded)
print("https://jetlog.app/import?data=" + encoded)
'
```

Split very large payloads across several links — URLs have length limits the API
does not.
