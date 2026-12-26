# Jetlog Import Guide

## Quick start

Two ways to bring flights into Jetlog:
- **Deeplink (jetlog://import?data=…)** – for end users/scripts that can open the Jetlog app.
- **External Partner API (https://jetlog.app/api/partner/v1/import)**: an HTTP endpoint for partners, meaning apps and services that send flights on behalf of pilots. Each pilot approves the partner once in the Jetlog app, and the partner calls the endpoint with an OAuth access token. The pilot chooses between two access levels when approving: the partner's own flights only, or the whole logbook, which also lets the partner read the logbook and propose changes that the pilot approves in the Jetlog app. Everything a connected partner can call is in **[PARTNER_API.md](PARTNER_API.md)**.

The **JSON payload is the same** for both flows (see "Payload schema" below).

**Auth, in one line:** External Partner API calls send `Authorization: Bearer <access_token>`. The partner gets the token by sending the pilot through an OAuth authorization code flow with PKCE, which the pilot approves in the Jetlog app. The pilot picks the access level in that approval, as described in [PARTNER_API.md](PARTNER_API.md#access-levels). The short version is under [External Partner API](#external-partner-api) in the Reference part below, and every request and error is in **[GETTING_STARTED.md](GETTING_STARTED.md)**.

A small [sample app](https://github.com/jvdvleuten/jetlog-sample-app) runs the connection flow, an import and the token refresh against a pilot's own account.

The earlier authentication with `Bearer <user_key>:<partner_key>` on `/external/v1/import` is **deprecated** but still works. It is described under [Deprecated: key authentication](#deprecated-key-authentication).

**The minimal payload** — identity for the deeplink, route for the API, nothing else required:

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

*Opening that link requires the Jetlog app; without it you land on an explanation page instead of a silent failure. Every other `jetlog.app/import` link in this repo and in EXAMPLES.md behaves the same way.*

Ready-to-use payloads for every field, crew, clearing a value, deleting a flight, day/night landings, and IATA conversion — each with its own clickable link and curl call: **[EXAMPLES.md](EXAMPLES.md)**.

Every example in this repo is validated by `python3 scripts/validate_examples.py`, and both flows' payloads are asserted against the real importers by tests in the backend and iOS repos — so an example that stops working fails a build rather than misleading you.

## Payload schema (shared)
Top-level keys:
```json
{
  "entries": [],
  "people": []
}
```

**Flight Entry (`entries`):**
| Field                  | Type   | Required | Description                               |
| :--------------------- | :----- | :------- | :----------------------------------------- |
| `type`                 | String | No       | Defaults to `"flight"` — a missing key or an explicit `null` both count as the default. `"flight"`, or `"fstd"` for a simulator session on the token route (see "Simulator sessions" below); any other value is not imported (see each flow's Behavior section for how that's reported). |
| `date`                 | String | Yes      | `YYYY-MM-DD`.                             |
| `flight_number`        | String | No       | Flight number.                            |
| `scheduled_off_blocks` | String | No       | Planned off-blocks, `HH:MM` zulu. `null` is treated as omitted; scheduled times are managed by Jetlog's flight tracking, so they can't be cleared by an import. |
| `scheduled_on_blocks`  | String | No       | Planned on-blocks, `HH:MM` zulu. Same as `scheduled_off_blocks` — `null` is treated as omitted, not a clear. |
| `registration`         | String | No       | Aircraft registration. Normalised to uppercase with separators stripped (`PH-BXD` → `PHBXD`). **Clearable** — an explicit `null` clears the registration you sent. While the entry has auto-update on, Jetlog may still display the aircraft it tracked for that flight. |
| `from`                 | String | No       | ICAO departure. A 3-letter IATA code is converted when recognised; an unrecognised one is stored as given. |
| `to`                   | String | No       | ICAO arrival. Same IATA handling as `from`. |
| `actual_from`          | String | No       | The airport actually departed from, when it differs from the plan — same IATA→ICAO conversion as `from`. **Clearable** — an explicit `null` clears a stored value on a match; omitting the key leaves it untouched. Only consulted while the entry's `update_flight_data` is `false` — send that explicitly, or supply an actual time (`off_blocks`/`airborne`/`touchdown`/`on_blocks`, which infers it), or the value is stored but not shown anywhere. |
| `actual_to`            | String | No       | The airport actually arrived at, when it differs from the plan — a diversion. Same rules as `actual_from`. |
| `off_blocks`           | String | No       | `HH:MM` zulu. **Clearable** — an explicit `null` clears a stored value on a match; omitting the key leaves it untouched. |
| `airborne`             | String | No       | `HH:MM` zulu. **Clearable**, same as `off_blocks`. |
| `touchdown`            | String | No       | `HH:MM` zulu. **Clearable**, same as `off_blocks`. |
| `on_blocks`            | String | No       | `HH:MM` zulu. **Clearable**, same as `off_blocks`. |
| `people`               | Array  | No       | Crew list (see below). `null` is treated as omitted — crew is merge-only, never wiped. |
| `takeoffs_and_landings`| Object | No       | `{ "takeoffs": n, "landings": n }`, or the day/night split `{ "takeoffs_day": n, "takeoffs_night": n, "landings_day": n, "landings_night": n }` — send **both** counts of whichever shape you use. Both flows accept either shape. **Clearable** — an explicit `null` clears it: the entry reads as 0 takeoffs / 0 landings, untracked. |
| `approaches`           | Array  | No       | Typed approach counts, e.g. `[{"type": "ils_cat1", "count": 2}, {"type": "rnp", "count": 1}]`. `count` is 1 or more; `type` is one of `ils_cat1`, `ils_cat2`, `ils_cat3`, `gls`, `rnp`, `rnp_ar`, `loc`, `vor`, `ndb`, `visual`, `circling`, `par`. **Clearable** — an explicit `null` clears the whole list. An item with an unrecognised `type` or a count below 1 is handled differently per flow — see "Where the two flows differ". |
| `via_stops`            | Array  | No       | Airfields flown to between `from` and `to`, in order, e.g. `[{"place": "LFTW", "kind": "touch_and_go"}, {"place": "LFMT", "kind": "full_stop"}]`. `kind` is `touch_and_go` or `full_stop`; at most 20 stops, a `place` of at most 255 characters. Each stop counts as one takeoff and one landing: when you send no `takeoffs_and_landings`, the automatic counts follow the number of stops. The first takeoff and the last landing are not in that: a new flight with N stops and no `takeoffs_and_landings` stores N takeoffs and N landings, so send the counts. A stop's `place` resolves like `from` and `to` (an IATA code is stored as its ICAO code). **Clearable** — an explicit `null` clears the list. Read by the External Partner API, and by the deeplink in a Jetlog app version that has via stops; an earlier app version ignores the key. See "Where the two flows differ". |
| `go_arounds`           | Integer| No       | Go-arounds flown, 0 or more. **Clearable** — an explicit `null` clears a stored value on a match; omitting the key leaves it untouched. |
| `passengers_on_board`  | Integer| No       | Passengers carried, 0 or more. **Clearable**, same as `go_arounds`. |
| `fuel_planned`         | Integer| No       | Planned fuel in **kilograms**, 0 or more — always kilograms, whatever unit the pilot displays in the app. **Clearable**, same as `go_arounds`. |
| `fuel_used`            | Integer| No       | Fuel actually used in **kilograms**, 0 or more. Same rules as `fuel_planned`. |
| `cargo_on_board`       | Integer| No       | Cargo carried in **kilograms**, 0 or more. Same rules as `fuel_planned`. |
| `remarks`              | String | No       | Free text, max 1000 characters. Longer text is never cut: the token route skips the row as `"invalid_field"` with `"remarks"` in `fields`, and the deeplink preview warns that the text will be shortened. **Never overwrites remarks the entry already has**, and `null` is always treated as omitted (never a wipe) — see the per-flow rules below. |
| `is_deleted`           | Bool   | No       | Soft-delete an entry this caller created. `false` restores one. `null` is treated as omitted — deletion state only ever changes on an explicit `true`/`false`. |
| `update_flight_data`   | Bool   | No       | Auto-update the entry from Jetlog's flight data sources (live airline/airport feeds — unrelated to this API). An explicit value always applies; `null` is treated as omitted, falling through to inference. On **create**, inference is `false` if any actual time (`off_blocks`/`airborne`/`touchdown`/`on_blocks`) is supplied with a real value — so your reported times are what's shown — else `true`; a `null` on one of those fields is a clear, not a supplied time, and never triggers this. On a **re-import/merge** of an existing entry, the inferred switch to `false` happens only when the import actually brings a new or changed real time; a `null` (a clear) never counts as a change, so a row that only clears a time leaves the stored setting untouched, and an identical re-import never flips it either. |

**Simulator sessions (`"type": "fstd"`, token route):**
| Field          | Type    | Required | Description |
| :------------- | :------ | :------- | :---------- |
| `date`         | String  | Yes      | `YYYY-MM-DD`. |
| `start_time`   | String  | Yes      | Start of the session, `HH:MM` zulu. |
| `end_time`     | String  | Yes      | End of the session, `HH:MM` zulu. |
| `session_type` | String  | No       | Free text, e.g. `"LPC"`. |
| `fstd_id`      | String  | No       | The simulator's device code, e.g. `"NL-250"`. When the pilot has no simulator with that code, Jetlog adds one, named after the known device or else the code. A simulator the pilot removed stays removed, and the session is saved without it. |
| `fstd_takeoffs`, `fstd_landings` | Integer | No | Takeoffs and landings flown in the simulator. |
| `approaches`, `go_arounds`, `remarks`, `is_completed`, `is_deleted`, `people` | | No | As for flights. |

A session is identified by `date` plus `start_time`. Sending the same session again updates it. Flight fields on a session (`flight_number`, `from`, `to`, times of a flight, `registration`, fuel and so on) are ignored.

Crew roles on a session are simulator codes only: `FSTD_TRN` trainee, `FSTD_INS` instructor, `FSTD_EXA` examiner, `FSTD_OBS` observer, `FSTD_SI` senior instructor, `FSTD_ACC` acceptance pilot, `FSTD_TECH` technical pilot, `FSTD_STANDIN` stand-in, `FSTD_INSP` flight inspector. A flight role skips the session as `"invalid_field"` with `"people.role"` in `fields` and a `message` that lists the allowed codes. The pilot is on a session only when `people` lists them (`"SELF"` or a person that matches the pilot) with a role.

**Flight `people` object:**
| Field    | Type   | Required | Description                                                          |
| :------- | :----- | :------- | :--------------------------------------------------------------------- |
| `ref_id` | String | Yes      | References `people.ref_id`, or `"SELF"` for yourself.               |
| `role`   | String | Yes      | Role on this flight (e.g. PIC, CP, Purser).                         |

**Person Entry (`people`):**
| Field             | Type   | Required | Description                        |
| :---------------- | :----- | :------- | :--------------------------------- |
| `ref_id`          | String | Yes      | Unique ID; reused in entries.      |
| `first_name`      | String | Yes      | First name.                        |
| `last_name`       | String | Yes      | Last name.                         |
| `default_role`    | String | No       | Default role.                      |
| `employee_number` | String | No       | Employee number.                   |
| `notes`           | String | No       | Free text about this person, at most 10000 characters. |

**Notes on people**
- You can use `SELF` in a flight without adding a top-level person for yourself.
- `ref_id` is payload-local: it links `entries[*].people[*].ref_id` to `people[*].ref_id` and is not stored.
- Whether an existing person can be modified by the payload differs per flow — for the External Partner API, see "People" under its Behavior section in Reference below.

## Reference

The deep semantics for both flows — read this when a payload doesn't behave the way you expected. Everything above is what you need for the common case.

### What a JSON `null` means depends on the field

Both flows follow the same two-tier rule for an explicit `null` on an entry
field:

**(a) Clearable value fields — `null` clears, omitting leaves untouched.**
`off_blocks`, `airborne`, `touchdown`, `on_blocks`, `registration`,
`takeoffs_and_landings`, `approaches`, `via_stops`, `go_arounds`, `passengers_on_board`,
`fuel_planned`, `fuel_used`, `cargo_on_board`, `actual_from`, and `actual_to` —
fifteen fields — treat an explicit `null` on a matching existing entry as a clear: the value
is removed (on the deeplink, `via_stops` only in a Jetlog app version that has via stops). Leaving the key out of the payload entirely, by contrast, leaves
whatever is already stored untouched — only a *literal* `null` clears.
Worked example: to blank out an `off_blocks` you imported earlier, re-send
the same identity with `"off_blocks": null`; the entry's other fields (e.g.
`airborne`) are untouched. On the External Partner API, a clear is applied
like an edit made in the app and syncs to the pilot's devices; it only ever
affects entries this key created — a clear can never land on an entry
another source or the pilot's own app wrote. `registration` is a partial
exception in what it displays afterward: the clear only ever removes the
registration you sent — while the entry has auto-update on, Jetlog may still
display the aircraft it tracked for that flight, right after the clear.
`actual_from`/`actual_to` are clearable on the External Partner API exactly
like the other eleven, but **not** on the deeplink: there, an explicit `null`
on either is treated the same as an omitted key — it never clears. See
"Where the two flows differ" below.

**(b) For these fields, `null` is treated as if the key were omitted —
never a clear** — each for its own reason:
- `type` — there is nothing to clear — it just means the default,
  `"flight"`.
- `is_deleted` — deletion state only changes on an explicit `true`/`false`,
  so a same-source soft-deleted match with `null` (or no mention at all)
  still reports `"deleted"` rather than being resurrected — see the skip
  reasons below.
- `update_flight_data` — `null` just falls through to the inference below.
- `people` — crew is merge-only — it can be added to, never wiped.
- `remarks` — remarks are never removed by an import — see the remarks
  rules below.
- `scheduled_off_blocks` / `scheduled_on_blocks` — scheduled times are
  managed by Jetlog's flight tracking, so they can't be cleared by an
  import.

**(c) Identity fields can't be cleared — by construction, not by
special-casing.** On the External Partner API, `from`/`to` sent as `null`
simply fails the `"missing_route"` requirement, so nothing is written — there
is nothing to clear. A `null` `date` or `flight_number` just participates in
matching as empty, and an empty value can never match a row that already has
a real value stored, so a "clear" via either is unreachable. On the
deeplink, identity is `flight_number` **or** `registration`: if `registration`
is nulled but `flight_number` still identifies the row, the clear still
applies to the matched entry (`registration` is one of the clearable value
fields above); if both are null, it's the per-row missing-identity error.

**(d) `""` is never a clear — don't send it.** Only a *literal* JSON `null`
clears (the (a) fields) or falls through to a default/inference (the (b)
fields); send the key as `null` or leave it out to be unambiguous. What `""`
actually does differs per flow:

- **External Partner API** — `""` is ignored for *every* field, treated as
  if the key were left out entirely: it never clears a stored value and
  never writes one. `"is_deleted": ""` does not resurrect a soft-deleted
  entry, and `"update_flight_data": ""` does not flip it to `true`.
- **Deeplink** — `""` in a text/time field (`registration`, the times) is
  unparsable and ignored; but `"type": ""` fails that row as an unsupported
  type, and `""` in a boolean field (`is_deleted`, `update_flight_data`)
  fails the row as malformed — both show up as per-row errors in the import
  review.

The deeplink shows every clear in its import preview — a "→ (empty)" line,
same as any other field change — before anything is written, so the user
always sees and confirms it.

This extends to the top level: `"entries": null` or `"people": null` are
treated as `[]`. Anything else that isn't a list there (a string, a number,
an object) — or a list containing anything that isn't an object, like
`"entries": [null]` — is rejected outright with a 400
`{"error": "invalid_payload"}` — a stable string, never a 500. One level
down, an entry whose own `people` value isn't a list of objects skips just
that row as `"invalid_field"` (with `"people"` in `fields`); sibling rows
still import.

**Remarks are never silently overwritten**

Remarks are the pilot's own text, so an import can add them but not quietly replace them:

- **External Partner API** — write-once. Remarks are written whenever the entry has none, so you can add them on a later import of a flight you sent earlier without them. Once an entry *has* remarks they are never replaced — whoever wrote them, your own earlier import or the pilot in the app. A partner cannot correct its own earlier remark.
- **Deeplink** — the import preview shows the remarks change as `existing → new` before anything is written, and offers a **Replace / Add** choice on that row. `Add` keeps the stored note and appends the imported text after it; re-importing the same text twice does not stack it. When the entry has no remarks yet, the imported value is simply written and no choice is offered.

**Where the two flows differ**

`people`, `type`, the *shape* of `takeoffs_and_landings` (plain vs. day/night), non-`"flight"` rows, and the `update_flight_data` inference behave the same way on both flows (optional/defaulted/tolerated). The null-clears-a-value-field rule (see the field table and ["What a JSON `null` means"](#what-a-json-null-means-depends-on-the-field) above) is shared for thirteen of the fifteen clearable fields, but not for `actual_from`/`actual_to` — see the table below. What's left genuinely differs — check these if you support both:

| | Deeplink | External Partner API |
| :-- | :-- | :-- |
| Entry required fields | `flight_number` **or** `registration` | `from` **and** `to` |
| `null` on `actual_from`/`actual_to` | Treated as omitted — never a clear | Clears the stored value, like the other thirteen clearable fields |
| An incomplete `{takeoffs, landings}` pair (only one of the two counts sent) — or an unrecognised explicit `takeoffs_and_landings.type` (anything other than `"auto"`/`"manual"`) | Entry still imports; only the counts are dropped, flagged as a per-row error in the import preview | Whole row skipped — `"invalid_field"`, e.g. `"fields": ["takeoffs_and_landings.landings"]` |
| An `approaches` item with an unrecognised `type`, or a count below 1 | Entry still imports; only the invalid items are dropped, flagged as a per-row error in the import preview | Whole row skipped — `"invalid_field"`, e.g. `"fields": ["approaches.type"]` |
| A `via_stops` item with an unrecognised `kind` or an empty `place`, or more than 20 stops | Entry still imports; only the invalid stops and those after the 20th are dropped, flagged as a per-row error in the import preview. An app version without via stops ignores the whole key | Whole row skipped — `"invalid_field"`, e.g. `"fields": ["via_stops.kind"]` or `["via_stops.place"]`; a `place` over 255 characters or a 21st stop also skips the row |
| `remarks` on a re-import | Replace / Add choice in the preview | Write-once; never overwritten |
| `remarks` over 1000 characters | Entry imports; the preview warns that the text will be shortened to 1000 characters | Whole row skipped — `"invalid_field"`, `"fields": ["remarks"]` |
| A control, bidi or zero-width character in `flight_number`, `from`, `to` or `aircraft_icao_code` | Removed from the code | Whole row skipped — `"invalid_field"`, naming the field |
| Unresolvable `people[].ref_id` | Kept for the import review to resolve | Entry still imports without that crew member; reported in the response's `warnings` array |
| Matching an existing person | May update their `default_role`, but only when the payload actually supplies one — omitting it never wipes an existing role; fills `notes` only when the stored note is empty; also matches on a single name | Never modifies an existing person; matches `employee_number` then first+last only |

### Deeplink Import

**URL format**
```
jetlog://import?data=<URL_ENCODED_JSON_STRING>
```
Steps:
1) Build JSON per schema above.  
2) URL-encode the JSON string.  
3) Open `jetlog://import?data=<encoded>` (click or `open "jetlog://..."`).  

The same `?data=` contract also works behind `https://jetlog.app/import?data=<encoded>` — that's the form you put in a web page or README, since a custom scheme isn't clickable there; the app parses both identically. See "Building a deeplink yourself" in EXAMPLES.md.

**JSON example**

```json
{
  "entries": [
    {
      "type": "flight",
      "date": "2025-12-10",
      "flight_number": "KL1023",
      "scheduled_off_blocks": "14:00",
      "registration": "PH-BXD",
      "from": "EHAM",
      "to": "EGLL",
      "off_blocks": "14:08",
      "airborne": "14:28",
      "touchdown": "14:55",
      "on_blocks": "15:05",
      "people": [
        {"ref_id": "SELF", "role": "PIC"},
        {"ref_id": "REF2", "role": "FO"},
        {"ref_id": "REF3", "role": "Purser"}
      ],
      "takeoffs_and_landings": {"takeoffs": 1, "landings": 1}
    }
  ],
  "people": [
    {"ref_id": "REF2", "first_name": "Fantas", "last_name": "Tico", "default_role": "FO", "employee_number": "00923"},
    {"ref_id": "REF3", "first_name": "Sally", "last_name": "Skyway", "default_role": "Purser", "employee_number": "01556"}
  ]
}
```

[▶ Open this example in Jetlog](https://jetlog.app/import?data=%7B%22entries%22%3A%5B%7B%22type%22%3A%22flight%22%2C%22date%22%3A%222025-12-10%22%2C%22flight_number%22%3A%22KL1023%22%2C%22scheduled_off_blocks%22%3A%2214%3A00%22%2C%22registration%22%3A%22PH-BXD%22%2C%22from%22%3A%22EHAM%22%2C%22to%22%3A%22EGLL%22%2C%22off_blocks%22%3A%2214%3A08%22%2C%22airborne%22%3A%2214%3A28%22%2C%22touchdown%22%3A%2214%3A55%22%2C%22on_blocks%22%3A%2215%3A05%22%2C%22people%22%3A%5B%7B%22ref_id%22%3A%22SELF%22%2C%22role%22%3A%22PIC%22%7D%2C%7B%22ref_id%22%3A%22REF2%22%2C%22role%22%3A%22FO%22%7D%2C%7B%22ref_id%22%3A%22REF3%22%2C%22role%22%3A%22Purser%22%7D%5D%2C%22takeoffs_and_landings%22%3A%7B%22takeoffs%22%3A1%2C%22landings%22%3A1%7D%7D%5D%2C%22people%22%3A%5B%7B%22ref_id%22%3A%22REF2%22%2C%22first_name%22%3A%22Fantas%22%2C%22last_name%22%3A%22Tico%22%2C%22default_role%22%3A%22FO%22%2C%22employee_number%22%3A%2200923%22%7D%2C%7B%22ref_id%22%3A%22REF3%22%2C%22first_name%22%3A%22Sally%22%2C%22last_name%22%3A%22Skyway%22%2C%22default_role%22%3A%22Purser%22%2C%22employee_number%22%3A%2201556%22%7D%5D%7D)

This same payload also imports unmodified through the External Partner API, since both flows share the same schema.

**Important notes**
- URL length: split if payloads are huge.
- `type` may be omitted (or sent as `null`) — it defaults to `"flight"`. Any other value, or a structurally malformed entry/person (bad types, a missing required key), is not silently dropped: it shows up as a per-row error in the import review instead, and the rest of the payload still imports.
- The top-level `people` key may be omitted — treated the same as `[]`.
- Errors: invalid fields/refs may yield partial or failed imports; see the row-error behavior above.
- Times are `HH:MM` zulu relative to the flight date.
- Opening a link never writes anything on its own — the app shows an import preview the user confirms.
- A row that deletes an existing entry (`is_deleted: true`) is called out in that preview and **starts unselected**: the user has to opt in before it is applied. Don't rely on a link alone to remove a flight.

### External Partner API

**Authentication**

A partner sends the access token a pilot approved: `Authorization: Bearer <access_token>`. The pilot chooses one of two access levels when approving.

| Level | Scope | What the token can do |
| :-- | :-- | :-- |
| Own flights | `import` | Add flights, and change or delete the flights the partner created, through the import route below. It cannot read the logbook or change anything else. |
| Whole logbook | `import read write` | The same, plus reading the logbook and proposing changes to flights, crew members and the pilot's own airports (places). A proposal changes nothing until the pilot approves it in the Jetlog app. |

The partner asks for `scope=import` or `scope=import read write`, and the `scope` of the token response says what the pilot granted, which can be less than was asked. Jetlog enables the whole logbook level for each partner separately, on request in the developer console. The app also needs a client secret, approved redirect addresses and no loopback address among them, see [Asking for a level](PARTNER_API.md#asking-for-a-level). An app that does not meet these gets the own flights level when it asks for more. The read routes, the proposals and all their errors are in [PARTNER_API.md](PARTNER_API.md).

How a partner gets a token, in short:
1. Register your app in the developer console at `https://jetlog.app/developers/console`. An overview for developers is at `https://jetlog.app/developers`. You sign in with a Jetlog account and fill in a form with the name pilots will see and the redirect addresses of your app. Nothing has to be hosted. Registering an app means agreeing to the Developer Terms, at `https://jetlog.app/developers/terms`, with a checkbox on the form. The console answers with an app id, which is your `client_id`. Instead of the form you can describe the app in a metadata document on your own domain (a small JSON file that carries the verification value from the console in the field `jetlog_developer`) and register its address, which is then your `client_id`. Jetlog reviews every app and emails the decision. Until then the app already works for your own Jetlog account, so you can build and test straight away. On the app's page in the console you can generate a client secret, which Jetlog shows once, and for an app registered with the form change the redirect addresses. Both ask for a code that Jetlog emails to the address of your account. A partner that already sends flights with the key pair does not register in the console. It writes to support@jetlog.app, and Jetlog links its document to its existing registration, see [MIGRATION.md](MIGRATION.md#linking-your-existing-registration).
2. Send the pilot to `https://jetlog.app/oauth/authorize` with `response_type=code`, your `client_id`, a `redirect_uri` you registered, `scope=import` (or `scope=import read write` to let the pilot choose the whole logbook level), `resource=https://jetlog.app/api/partner/v1`, a `state` and a PKCE S256 `code_challenge`. The pilot approves in the Jetlog app.
3. Exchange the code at `https://jetlog.app/oauth/token`. The answer holds an access token (valid for 1 hour), a refresh token (valid for 90 days) and the granted `scope`. An app that has a client secret sends it as `client_secret` in the body of this request and of every refresh, and keeps the same refresh token on every refresh. Without the secret the answer is `401` with `{"error":"invalid_client"}`, and the code or refresh token can be used again with the right secret. An app without a client secret gets a new refresh token with every refresh and stores it each time.
4. Call the endpoint below with the access token. When it expires, or a call answers `401`, refresh at the same token endpoint. When the refresh fails, the pilot connects again.
5. To disconnect a pilot, send the refresh token to `https://jetlog.app/oauth/revoke`. That ends the whole connection. Each time a pilot connects an app, Jetlog emails the pilot about it.

The redirect URI of a phone app is an https link the app has claimed, and the redirect URI of a server is an ordinary https callback. Custom schemes are not accepted. The registration in the console, the metadata document, the PKCE values, phone apps, servers and refresh rules are covered in [GETTING_STARTED.md](GETTING_STARTED.md).

**Endpoint**
```
POST /api/partner/v1/import
Content-Type: application/json
Authorization: Bearer <access_token>
```

Send at most 200 entries and 1000 people per request, in a JSON body of at most 2 MB, with the `people` those entries refer to. The errors that belong to this route:

| Status | Body | Meaning |
| :-- | :-- | :-- |
| `401` | `{"error":"invalid_token"}` | The token is missing, unknown, expired, revoked, or meant for another resource. Refresh it once; if that fails, the pilot connects again. |
| `403` | `{"error":"integration_disabled"}` | The partner registration is switched off. |
| `403` | `{"error":"insufficient_scope"}` | The token does not carry the `import` scope. |
| `413` | `{"error":"too_many_entries","max":200}` | More than 200 entries in one request. Nothing is written. |
| `413` | `{"error":"too_many_people","max":1000}` | More than 1000 people in one request. Nothing is written. |
| `413` | `{"error":"payload_too_large","max_bytes":2097152}` | The body is larger than 2 MB. The limit holds however the body is sent, also without a `Content-Length` header, and it is applied before anything else. Nothing is written. |
| `429` | `Retry-After` header | Too many requests. Wait that many seconds. |

Entries created through the older key authentication stay the partner's own after it switches to tokens, so a token can amend or delete them.

**Behavior**
- Entry match: per user by `date + flight_number + from + to`; updates or creates accordingly.
- Required fields: `from` and `to` must be provided for the External Partner API.
- Soft-delete: `is_deleted: true` deletes only the caller's own external entries. Sending `is_deleted: false` for the same flight restores one you previously deleted. A row with `is_deleted: true` that matches no flight the caller added is skipped as `"unknown"` and nothing is written.
- Re-importing a flight you've soft-deleted: if the row doesn't mention `is_deleted` at all, it is skipped (reason `"deleted"`) rather than silently un-deleting a row this caller can't see. Send `is_deleted: false` to actually restore it.
- Entries from another source (the app itself, a roster import, another partner) are never modified. A row that adds or amends one comes back as `"duplicate"` in `skipped`, and a row with `is_deleted: true` comes back as `"unknown"`. This is about *live* rows only: if that other source's entry is itself soft-deleted, its identity is free — importing the same flight creates a new, live row alongside the deleted one rather than resurrecting or merging into it.
- People:
  - A submitted person is matched against the people the user already has: first by `employee_number`, otherwise by `first_name` + `last_name` (ignoring case and surrounding whitespace).
  - **A matched person is reused but never modified.** The API will not rename an existing contact, change their `default_role`, alter their `employee_number`, or change their `notes` — this includes the user's own profile. Only a person matching nothing is created, using every field supplied.
  - `SELF` = the authenticated user. A submitted person that matches the user's own profile resolves to it instead of creating a duplicate contact.
  - Two `ref_id`s resolving to the same person collapse to one crew assignment on an entry (the first `role` wins). A `ref_id` that resolves to nothing does not fail the entry: it imports without that crew member, and the response's `warnings` array gets an entry for it (see below).
  - Crew is merged, never replaced: omitting `people` — or sending `[]` — on a re-import keeps the existing crew. There is no way to remove crew from an entry via this API.
- Success: `{"data": "OK", "skipped": [...]}`, plus an additive `"warnings"` array when there's something to report (omitted entirely otherwise). Errors return `{"error": "<message>"}` where `<message>` is always one of a short, stable set of strings (e.g. `"invalid_user"`, `"update_failed"`, `"import_failed"`) — never raw internal error details, a stack trace, or an internal id.

#### Skip reasons and warnings — the full list

- `"duplicate"`: entry matches an existing entry from a different source (fields: `date`, `flight_number`, `from`, `to`, `reason`). A row with `"is_deleted": true` is never answered this way, see `"unknown"`.
- `"missing_route"`: entry lacks `from` and `to` (fields: `date`, `flight_number`, `reason`).
- `"unsupported_type"`: entry `type` is neither `"flight"` nor `"fstd"` (fields: `date`, `flight_number`, `type`, `reason`). Nothing is stored for it.
- `"missing_session_times"`: a simulator session lacks `date`, `start_time` or `end_time` (fields: `date`, `type`, `start_time`, `end_time`, `reason`).

Skips of a simulator session carry `date`, `type` (`"fstd"`), `start_time` and `reason` instead of the flight fields, and use the same reasons: `"duplicate"` (the pilot already has a session from another source at that date and start), `"duplicate_in_payload"` (the same start twice in one request, the last one is imported), `"deleted"`, `"unknown"` and `"invalid_field"`.
- `"duplicate_in_payload"`: this same `(date, flight_number, from, to)` identity appears more than once in this payload; the **last** occurrence is imported and the earlier one(s) are reported this way (fields: `date`, `flight_number`, `from`, `to`, `reason`).
- `"deleted"`: a same-source entry with this identity exists but is soft-deleted, and this row doesn't say anything about `is_deleted` (fields: `date`, `flight_number`, `from`, `to`, `reason`). Send `is_deleted: false` to restore it instead.
- `"unknown"`: the row has `"is_deleted": true` and matches no flight this caller added (fields: `date`, `flight_number`, `from`, `to`, `reason`). Nothing is written. The answer is the same whether or not the pilot has that flight from another source.
- `"invalid_field"`: the row failed the same field-level validation a direct write would (an unparsable time, an incomplete `takeoffs_and_landings` pair, ...) — only this row is skipped (fields: `date`, `flight_number`, `reason`, `fields` — an array of the failing field names). A field inside an embedded object like `takeoffs_and_landings` is named with a dot, e.g. `"takeoffs_and_landings.landings"` for a missing landings count — not just `"landings"`.

Warnings: an entry that imports but references a `people[].ref_id` that doesn't resolve to a known person adds one entry to the top-level `"warnings"` array: `{"date", "flight_number", "ref_id", "reason": "unresolved_person_ref"}`. The flight itself still imports, just without that crew member.

Rows are independent: a skipped, deleted, or invalid row never prevents the rest of the payload from importing. A request that can't be processed at all (bad auth, unparsable JSON, a batch-level failure) returns a non-200 `{"error": "..."}`. This does **not** always mean nothing was written: `people` and `entries` are committed in separate transactions, people first — if the batch fails while processing `entries`, any `people` rows that were newly created from this same payload are already persisted even though the request as a whole reports non-200. It's safe to resend the same payload afterward: those people will simply match on the retry instead of being duplicated.

**Example request**

```json
{
  "entries": [
    {
      "type": "flight",
      "date": "2025-12-10",
      "flight_number": "KL1023",
      "from": "EHAM",
      "to": "EGLL",
      "people": [{"ref_id": "SELF", "role": "PIC"}]
    }
  ],
  "people": []
}
```

```sh
curl -X POST https://jetlog.app/api/partner/v1/import \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "entries":[
      {
        "type":"flight",
        "date":"2025-12-10",
        "flight_number":"KL1023",
        "from":"EHAM",
        "to":"EGLL",
        "people":[{"ref_id":"SELF","role":"PIC"}]
      }
    ],
    "people":[]
  }'
```

This payload is also deeplink-valid — clicking it opens the same import in the app, confirming the schema is shared in both directions:

[▶ Open this example in Jetlog](https://jetlog.app/import?data=%7B%22entries%22%3A%5B%7B%22type%22%3A%22flight%22%2C%22date%22%3A%222025-12-10%22%2C%22flight_number%22%3A%22KL1023%22%2C%22from%22%3A%22EHAM%22%2C%22to%22%3A%22EGLL%22%2C%22people%22%3A%5B%7B%22ref_id%22%3A%22SELF%22%2C%22role%22%3A%22PIC%22%7D%5D%7D%5D%2C%22people%22%3A%5B%5D%7D)

**Example response**
```json
{"data": "OK", "skipped": []}
```

Full worked examples of every `skipped`/`warnings` shape (all eight skip reasons, plus the warnings array) live in EXAMPLES.md's ["Reading the API response"](EXAMPLES.md#reading-the-api-response) — every reason is asserted by the backend test suite.

#### Deprecated: key authentication

Partners that integrated before token authentication authenticate with two keys on a separate URL. This still works, and the payload, the behavior and the response are the same as described above. New integrations use tokens and start with [GETTING_STARTED.md](GETTING_STARTED.md), and existing ones move over with [MIGRATION.md](MIGRATION.md).

- Header: `Authorization: Bearer <user_key>:<partner_key>`
- `user_key`: server-generated when a user enables the external source. When the pilot uses "Sign Out Everywhere" in the Jetlog app, the pilot's user key is replaced. The old key then answers `401` with `invalid_user_key`, and the pilot has to copy the new key into your app.
- `partner_key`: issued per integration.

```
POST /external/v1/import
Content-Type: application/json
Authorization: Bearer <user_key>:<partner_key>
```

```sh
curl -X POST https://jetlog.app/external/v1/import \
  -H "Authorization: Bearer $USER_KEY:$PARTNER_KEY" \
  -H "Content-Type: application/json" \
  -d @payload.json
```

Responses from this route carry `Deprecation: true` and a `Link` header with `rel="deprecation"` that points to [MIGRATION.md](MIGRATION.md). No cut-off date is set. When one is, it will be announced, responses will also carry a `Sunset` header, and after that moment the route answers `410` with `{"error":"legacy_auth_removed"}`. Entries created with the keys stay owned by the same partner when it switches to tokens.

Requests with a missing or wrong key are limited to 20 per 15 minutes for each IP address. Beyond that the route answers `429` with `{"error":"rate_limited","retry_after":<seconds>}` and a `Retry-After` header. Requests with valid keys are not limited by this. When the pilot's account is scheduled for deletion, the route answers `403` with `{"error":"deletion_scheduled"}` and writes nothing. The same keys work again if the pilot cancels the deletion in the Jetlog app.

## Tips
- Keep `ref_id` unique in `people`; reuse in `entries[*].people`.
- Use UTC for times; `date` is `YYYY-MM-DD`.
- Batch large external imports (at most 200 entries, 1000 people and 2 MB per request on the token route); split deeplinks if URLs get too long.
