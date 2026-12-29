#!/usr/bin/env python3
"""Validate every example payload published in this repo.

Catches the class of mistake that is invisible to review but breaks integrators:
a payload that is not valid JSON, a deeplink whose encoded `data=` does not
decode, an example that violates a rule the docs themselves state, a curl
`-d` body that has drifted from the JSON block it illustrates, an orphan
"Open this example in Jetlog" link with nothing to pair it to, or a clickable
link whose encoded payload has drifted from the JSON block sitting right next
to it. It also checks the authentication the docs show: every curl to a partner
route uses an access token, the key route appears only under a "Deprecated"
heading, and the OAuth examples in GETTING_STARTED.md agree with each other (one
sample app id and one metadata document, and the same client_id, redirect_uri,
scope and resource in every request). PARTNER_API.md gets the same treatment for its own examples:
every curl names a real partner route with the right method, query parameters
and body, every proposal request follows the operations format, every response
has the documented shape, and the examples agree with each other. Markdown
links to a heading must resolve, and so must every link to another guide.

This is a docs-only check — it needs nothing but Python. It cannot tell you what
the server DOES with a payload; the two code repos own that:

  jetlog     test/jetlog_web/controllers/api/documented_examples_test.exs
  jetlog_ios JetlogCoreTests/Helpers/Importers/DocumentedDeeplinkExamplesTests.swift

Both mirror these payloads verbatim and assert the documented outcome. If you
change an example here, change it there too.

Usage: python3 scripts/validate_examples.py
"""

import datetime
import json
import pathlib
import re
import sys
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS = ["README.md", "EXAMPLES.md"]
GETTING_STARTED = "GETTING_STARTED.md"
MIGRATION = "MIGRATION.md"
PARTNER = "PARTNER_API.md"
ALL_DOCS = DOCS + [GETTING_STARTED, MIGRATION, PARTNER]
TOKEN_ROUTE = "https://jetlog.app/api/partner/v1/import"
PARTNER_BASE = "https://jetlog.app/api/partner/v1"
KEY_ROUTE = "https://jetlog.app/external/v1/import"
OAUTH_BASE = "https://jetlog.app/oauth/"
RESOURCE = "https://jetlog.app/api/partner/v1"

errors: list[str] = []
checked = {
    "json": 0,
    "curl": 0,
    "deeplink": 0,
    "links_matched": 0,
    "curl_matched": 0,
    "auth_blocks": 0,
    "start_curl": 0,
    "anchors": 0,
    "partner_curl": 0,
    "partner_json": 0,
}


def fail(where: str, msg: str) -> None:
    errors.append(f"{where}: {msg}")


def check_entries_payload(where: str, payload: object, *, deeplink: bool) -> None:
    """The rules the docs state for a payload, per flow."""
    if not isinstance(payload, dict):
        fail(where, "payload is not a JSON object")
        return

    entries = payload.get("entries")
    if not isinstance(entries, list):
        fail(where, "missing or non-list `entries`")
        return

    # Both flows now default an omitted top-level `people` key to `[]` and a
    # missing/null entry `type` to `"flight"` — no longer flagged as mistakes.

    for i, entry in enumerate(entries):
        at = f"{where} entries[{i}]"
        if not isinstance(entry, dict):
            fail(at, "entry is not an object")
            continue

        if deeplink and not (entry.get("flight_number") or entry.get("registration")):
            fail(at, "a deeplink entry needs `flight_number` or `registration`")

        if not deeplink and not (entry.get("from") and entry.get("to")):
            fail(at, "an API entry needs `from` and `to`")

        date = entry.get("date")
        if isinstance(date, str) and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
            fail(at, f"date {date!r} is not the documented YYYY-MM-DD")

        tal = entry.get("takeoffs_and_landings")
        if isinstance(tal, dict):
            auto = "takeoffs" in tal or "landings" in tal
            day_night = any(k in tal for k in ("takeoffs_day", "takeoffs_night", "landings_day", "landings_night"))
            if auto and not ("takeoffs" in tal and "landings" in tal):
                fail(at, "the `{takeoffs, landings}` shape must carry BOTH counts")
            if day_night and not all(
                k in tal for k in ("takeoffs_day", "takeoffs_night", "landings_day", "landings_night")
            ):
                fail(at, "the day/night shape must carry all four counts")
            # Both flows accept either shape now (day/night used to be API-only).


def is_deeplink_safe(payload: object) -> bool:
    """Mirrors the deeplink identity rule: non-empty entries, each with
    flight_number or registration."""
    if not isinstance(payload, dict):
        return False
    entries = payload.get("entries")
    if not isinstance(entries, list) or not entries:
        return False
    return all(
        isinstance(e, dict) and (e.get("flight_number") or e.get("registration")) for e in entries
    )


def decode_link(encoded: str) -> object:
    return json.loads(urllib.parse.unquote(encoded))


for name in DOCS:
    text = (ROOT / name).read_text()

    # --- Fenced json blocks that look like import request payloads, kept in
    # document order with their byte offsets so we can pair each one with the
    # nearest curl body and the nearest "Open this example in Jetlog" link
    # that follow it. Entries are (start_offset, end_offset,
    # parsed_payload_or_None). A response example (one with a top-level
    # "data" key) is never mixed in here — it never contains the substring
    # `"entries"` that gates this loop, since `skipped`/`warnings` rows carry
    # `date`/`flight_number`, not an `entries` key. ---
    json_blocks = []
    for m in re.finditer(r"```json\n(.*?)\n```", text, re.S):
        block = m.group(1)
        if '"entries"' not in block:
            continue
        try:
            payload = json.loads(block)
        except json.JSONDecodeError as e:
            fail(f"{name} json block", f"invalid JSON: {e}")
            json_blocks.append((m.start(), m.end(), None))
            continue
        checked["json"] += 1
        json_blocks.append((m.start(), m.end(), payload))
        check_entries_payload(f"{name} json block", payload, deeplink=False)

    # --- curl `-d` request bodies, position-tracked so each one can be paired
    # with the JSON block it illustrates (same pairing style as the links
    # below): the copy an integrator actually pastes gets the same drift
    # check as the pretty-printed block next to it. ---
    curl_positions = []  # (start_offset, parsed_payload)
    for sh_m in re.finditer(r"```sh\n(.*?)\n```", text, re.S):
        block = sh_m.group(1)
        block_start = sh_m.start(1)
        for body_m in re.finditer(r"-d '(.*?)'", block, re.S):
            try:
                payload = json.loads(body_m.group(1))
            except json.JSONDecodeError as e:
                fail(f"{name} curl body", f"invalid JSON: {e}")
                continue
            checked["curl"] += 1
            check_entries_payload(f"{name} curl body", payload, deeplink=False)
            curl_positions.append((block_start + body_m.start(), payload))

    # --- Encoded deeplinks: the raw `jetlog://import?data=...` scheme form,
    # and the clickable `https://jetlog.app/import?data=...` launcher form
    # markdown links render as (the one that actually appears in the docs
    # now). Both carry the same `data=` contract. ---
    link_positions = []  # (start_offset, encoded_string, parsed_payload)

    for m in re.finditer(r"jetlog://import\?data=([^\s`\"\)]+)", text):
        encoded = m.group(1)
        if not encoded.startswith("%7B"):
            continue  # a placeholder like <encoded>, not a real link
        try:
            payload = decode_link(encoded)
        except json.JSONDecodeError as e:
            fail(f"{name} deeplink", f"`data=` does not decode to JSON: {e}")
            continue
        checked["deeplink"] += 1
        link_positions.append((m.start(), encoded, payload))
        check_entries_payload(f"{name} deeplink", payload, deeplink=True)

    for m in re.finditer(r"https://jetlog\.app/import\?data=([^\s`\")]+)", text):
        encoded = m.group(1)
        if not encoded.startswith("%7B"):
            continue  # a placeholder, not a real link
        try:
            payload = decode_link(encoded)
        except json.JSONDecodeError as e:
            fail(f"{name} jetlog.app link", f"`data=` does not decode to JSON: {e}")
            continue
        checked["deeplink"] += 1
        link_positions.append((m.start(), encoded, payload))
        check_entries_payload(f"{name} jetlog.app link", payload, deeplink=True)

    link_positions.sort(key=lambda t: t[0])

    # --- Every request JSON block (json_blocks only ever holds requests — a
    # response example has no top-level "entries" key, so it never passed the
    # gate above) is paired against whatever curl body and/or link sits in its
    # gap — from the end of this block up to the start of the next one. A curl
    # body is only compared when one is present in the gap (not every block
    # has a companion curl call, e.g. the bare payload-schema illustration).
    # A link, by contrast, is REQUIRED whenever the payload is deeplink-safe,
    # and exactly one is allowed: a second/orphan link in the same gap is an
    # error, not something to silently ignore. ---
    request_blocks = [(start, end, payload) for start, end, payload in json_blocks if payload is not None]
    for idx, (start, end, payload) in enumerate(request_blocks):
        where = f"{name} json block at offset {start}"

        next_block_start = (
            request_blocks[idx + 1][0] if idx + 1 < len(request_blocks) else len(text)
        )

        curl_candidate = next(
            (cp for cp in curl_positions if end <= cp[0] < next_block_start),
            None,
        )
        if curl_candidate is not None:
            _, curl_payload = curl_candidate
            if curl_payload != payload:
                fail(
                    where,
                    "the curl `-d` body's JSON does not match the adjacent JSON block",
                )
            else:
                checked["curl_matched"] += 1

        if not is_deeplink_safe(payload):
            continue  # this example was never meant to be opened as a link

        link_candidates = [lp for lp in link_positions if end <= lp[0] < next_block_start]
        if not link_candidates:
            fail(where, "deeplink-safe example has no matching Open-in-Jetlog link")
            continue
        if len(link_candidates) > 1:
            fail(
                where,
                f"{len(link_candidates)} Open-in-Jetlog links follow this example — "
                "expected exactly one (orphan link?)",
            )
            continue

        _, encoded, link_payload = link_candidates[0]
        if link_payload != payload:
            fail(
                where,
                "the Open-in-Jetlog link's decoded payload does not match the adjacent JSON block",
            )
        else:
            checked["links_matched"] += 1

# The routes of the partner API with the scope each one needs. Mirrors the routes
# table in PARTNER_API.md, which the check below compares against.
PARTNER_ROUTES = {
    ("POST", "/import"): "import",
    ("GET", "/me"): "read",
    ("GET", "/entries"): "read",
    ("GET", "/entries/:id"): "read",
    ("GET", "/people"): "read",
    ("GET", "/aircraft"): "read",
    ("GET", "/places"): "read",
    ("GET", "/totals"): "read",
    ("POST", "/changes"): "write",
    ("GET", "/changes/:id"): "write",
}
LEVELS = {"import", "import read write"}


def partner_template(url: str) -> str:
    """Turns .../entries/<id> and .../changes/<id> into the route template."""
    return re.sub(r"^(https://jetlog\.app/api/partner/v1/(?:entries|changes))/[^/]+$", r"\1/:id", url)


def heading_slug(heading: str) -> str:
    """GitHub's anchor for a heading: lowercase, punctuation dropped, spaces to hyphens."""
    heading = heading.replace("`", "").strip().lower()
    return re.sub(r"[^\w\- ]", "", heading).replace(" ", "-")


def headings_of(text: str) -> list[tuple[int, str]]:
    """(offset, heading text) for every markdown heading outside code fences."""
    found = []
    for m in re.finditer(r"^(```.*?^```)|^#{1,6} +(.+?)\s*$", text, re.S | re.M):
        if m.group(2):
            found.append((m.start(), m.group(2)))
    return found


def check_auth_blocks(name: str, text: str, headings: list[tuple[int, str]]) -> None:
    """URLs and the Authorization header of every sh block that talks to Jetlog."""
    allowed = {KEY_ROUTE} | {OAUTH_BASE + p for p in ("authorize", "token", "revoke")}
    allowed |= {PARTNER_BASE + path for _, path in PARTNER_ROUTES}
    for m in re.finditer(r"```sh\n(.*?)\n```", text, re.S):
        block = m.group(1)
        urls = [
            partner_template(u.split("?")[0])
            for u in re.findall(r"(?<!resource=)https://jetlog\.app/(?:external|api|oauth)/[^\s\"'\\]+", block)
        ]
        if not urls:
            continue
        checked["auth_blocks"] += 1
        where = f"{name} sh block at offset {m.start()}"
        for url in urls:
            if url not in allowed:
                fail(where, f"unexpected Jetlog URL {url}")
        if any(u.startswith(PARTNER_BASE) for u in urls) and 'Authorization: Bearer $ACCESS_TOKEN"' not in block:
            fail(where, "a partner route call must send `Authorization: Bearer $ACCESS_TOKEN`")
        if KEY_ROUTE in urls:
            under = [h for off, h in headings if off < m.start()]
            if name == "EXAMPLES.md" or not under or "deprecated" not in under[-1].lower():
                fail(where, "the key route may only appear under a heading that says Deprecated")
            if "Bearer $USER_KEY:$PARTNER_KEY" not in block:
                fail(where, "a key route call must send `Bearer $USER_KEY:$PARTNER_KEY`")


def check_anchors() -> None:
    """Every `](#anchor)` and `](FILE.md#anchor)` link must hit a real heading, and every
    `](FILE.md)` link must name a guide of this repo."""
    slugs = {}
    for doc in ALL_DOCS:
        slugs[doc] = {heading_slug(h) for _, h in headings_of((ROOT / doc).read_text())}
    for doc in ALL_DOCS:
        text = (ROOT / doc).read_text()
        for m in re.finditer(r"\]\(([A-Za-z_]+\.md)?#([^)\s]+)\)", text):
            target = m.group(1) or doc
            checked["anchors"] += 1
            if m.group(2) not in slugs.get(target, set()):
                fail(f"{doc} link", f"#{m.group(2)} is not a heading in {target}")
        for m in re.finditer(r"\]\(([A-Za-z_]+\.md)\)", text):
            checked["anchors"] += 1
            if not (ROOT / m.group(1)).is_file():
                fail(f"{doc} link", f"{m.group(1)} is not a file of this repo")


APP_ID_RE = r"jetlog_app_[A-Za-z0-9_-]{43}"


def sample_app_id() -> str:
    """The one sample app id of the docs: the app id that GETTING_STARTED.md shows as what the
    registration form answers with. Every `client_id` in every example must be this one."""
    text = (ROOT / GETTING_STARTED).read_text()
    form = re.search(r"^#### With a form\n(.*?)(?=^#{1,4} )", text, re.S | re.M)
    found = re.search(rf"^```\n({APP_ID_RE})\n```", form.group(1) if form else "", re.M)
    if not found:
        fail(GETTING_STARTED, "the section 'With a form' must show the app id of the form's answer in a code block, jetlog_app_ plus 43 base64url characters")
        return ""
    return found.group(1)


def check_getting_started() -> tuple[dict | None, str]:
    """GETTING_STARTED.md: JSON parses, the metadata document obeys its own rules, the
    OAuth requests use the sample app id and the document's redirect addresses, and the
    import example is a valid API payload."""
    text = (ROOT / GETTING_STARTED).read_text()
    app_id = sample_app_id()
    document = None
    for m in re.finditer(r"```json\n(.*?)\n```", text, re.S):
        try:
            parsed = json.loads(m.group(1))
        except json.JSONDecodeError as e:
            fail(f"{GETTING_STARTED} json block", f"invalid JSON: {e}")
            continue
        checked["json"] += 1
        if isinstance(parsed, dict) and "redirect_uris" in parsed:
            document = parsed
        if isinstance(parsed, dict) and "access_token" in parsed:
            if (parsed.get("token_type"), parsed.get("expires_in"), parsed.get("scope")) != ("Bearer", 3600, "import"):
                fail(f"{GETTING_STARTED} token response", "token_type, expires_in and scope must be Bearer, 3600 and import")

    if document is None:
        fail(GETTING_STARTED, "no metadata document example found")
        return None, app_id
    # The verification value of the developer console: `jld_` and 26 lowercase base32
    # characters. It is not a secret, so the example shows a value shaped like a real one.
    if not re.fullmatch(r"jld_[a-z2-7]{26}", str(document.get("jetlog_developer", ""))):
        fail(f"{GETTING_STARTED} metadata document", "`jetlog_developer` must be present and shaped like jld_ plus 26 lowercase base32 characters")
    doc_client_id = document.get("client_id", "")
    name = document.get("client_name", "")
    uris = document.get("redirect_uris", [])
    if not doc_client_id.startswith("https://") or ":" in doc_client_id.split("/")[2]:
        fail(f"{GETTING_STARTED} metadata document", "client_id must be an https URL on port 443")
    if not (0 < len(name) <= 64 and re.fullmatch(r"[\x20-\x7E]+", name)):
        fail(f"{GETTING_STARTED} metadata document", "client_name must be 1 to 64 printable ASCII characters")
    if not uris or not all(isinstance(u, str) and u.startswith("https://") and len(u) <= 255 for u in uris):
        fail(f"{GETTING_STARTED} metadata document", "redirect_uris must be a non-empty list of https URIs")

    # Every request in the guide uses the sample app id, a redirect address of the document
    # (the sample app registered the same addresses), and the fixed values.
    for m in re.finditer(r"```sh\n(.*?)\n```", text, re.S):
        block = m.group(1)
        for key, expected in (("client_id", {app_id}), ("redirect_uri", set(uris)), ("resource", {RESOURCE}), ("scope", {"import"})):
            for raw in re.findall(rf"[?&\"\s]{key}=([^&\"\s]+)", block):
                value = urllib.parse.unquote(raw)
                if value not in expected:
                    fail(f"{GETTING_STARTED} sh block at offset {m.start()}", f"{key}={value} does not match the sample app id / the metadata document / fixed values")
        if TOKEN_ROUTE in block:
            for body_m in re.finditer(r"-d '(.*?)'", block, re.S):
                try:
                    payload = json.loads(body_m.group(1))
                except json.JSONDecodeError as e:
                    fail(f"{GETTING_STARTED} curl body", f"invalid JSON: {e}")
                    continue
                checked["start_curl"] += 1
                check_entries_payload(f"{GETTING_STARTED} curl body", payload, deeplink=False)
    return document, app_id


# ---------------------------------------------------------------------------
# PARTNER_API.md
# ---------------------------------------------------------------------------

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
CLOCK = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
CLOCK_SECONDS = re.compile(r"([01]\d|2[0-3]):[0-5]\d:[0-5]\d")
STATUSES = {"pending", "applied", "rejected", "expired", "stale", "failed", "revoked"}
PROPOSAL_FIELDS = {
    "id", "status", "client_kind", "client_name", "summary", "operations", "preview", "counts",
    "error", "expires_at", "decided_at", "applied_batch_id", "reverted_indices", "created_at",
}
PREVIEW_FIELDS = {"index", "op", "resource", "id", "before", "after", "changed_fields"}
OPERATION_FIELDS = {"op", "resource", "id", "data", "add_self"}
# What `data` may carry for the two resources a partner proposes changes on: exactly the
# fields the pilot is shown a before and an after value for, and nothing else.
ENTRY_DATA_KEYS = {
    "type", "flight_number", "date", "registration", "from", "to", "off_blocks", "airborne",
    "touchdown", "on_blocks", "remarks", "people", "is_deleted",
}
ENTRY_TIME_KEYS = {"off_blocks", "airborne", "touchdown", "on_blocks"}
PLACE_DATA_KEYS = {
    "code", "icao", "iata", "name", "latitude", "longitude", "country_code", "timezone", "kind",
    "is_deleted",
}
# On a flight Jetlog tracks, these follow the flight feed: a proposal for them is refused.
FEED_KEYS = ENTRY_TIME_KEYS | {"registration"}
PERSON_DATA_KEYS = {
    "first_name", "last_name", "default_role", "employee_number", "notes",
    "is_imported_from_other_logbook", "is_deleted",
}
MAX_CREW = 20
MAX_OPEN_PER_CONNECTION = 5
BODY_LIMITS = {"POST /changes": 262144, "POST /import": 2097152}
# Messages of the 422 refusals, as templates.
REFUSAL_TEMPLATES = [
    "connected apps cannot propose {key}",
    "Jetlog would show a different value than the one proposed for this flight, because the flight follows the flight feed, so connected apps cannot propose it",
    "Jetlog would show a different value than the one proposed for this flight, so connected apps cannot propose it",
    "duplicate entry id",
    'connected apps can only add flights (type "flight")',
    'connected apps can only change flights (type "flight")',
    "connected apps cannot propose changes to {resource}",
    "at most 20 crew members per flight",
    "each crew member is an object with person_id and role",
    "must be a list of crew members",
    "must be a single value",
    "a delete carries no data",
    "a deletion carries no other data",
    "must be true or false",
    "must not contain control, bidi or zero-width characters",
    "must not contain the NUL character (U+0000)",
    "must be valid UTF-8 text",
]
REFUSAL_PATTERNS = [
    re.compile(r"connected apps cannot propose \w+"),
    re.compile(r"Jetlog would show a different value than the one proposed for this (flight|person), because the flight follows the flight feed, so connected apps cannot propose it"),
    re.compile(r"Jetlog would show a different value than the one proposed for this (flight|person|place), so connected apps cannot propose it"),
    re.compile(r"duplicate (entry|person|place) id [0-9a-f-]{36} within this proposal"),
    re.compile(r'connected apps can only (add|change) flights \(type "flight"\)'),
    re.compile(r"connected apps cannot propose changes to \w+"),
    re.compile(r"at most 20 crew members per flight"),
    re.compile(r"each crew member is an object with person_id and role"),
    re.compile(r"must be a list of crew members"),
    re.compile(r"must be a single value"),
    re.compile(r"a delete carries no data, \w+ is not allowed"),
    re.compile(r"a deletion carries no other data, \w+ is not allowed"),
    re.compile(r"must be true or false"),
    re.compile(r"(entry|person|place) [0-9a-f-]{36} not found"),
    re.compile(r"unknown person_id\(s\): .+"),
    re.compile(r"must not contain control, bidi or zero-width characters"),
    re.compile(r"must not contain the NUL character \(U\+0000\)"),
    re.compile(r"must be valid UTF-8 text"),
]
ENTRIES_QUERY = {
    "from", "to", "type", "registration", "airport", "flight_number", "person_id", "role",
    "limit", "after_date", "after_id",
}
TOTALS_QUERY = {"from", "to"}
PLACES_QUERY = {"q", "limit", "offset"}
CALCULATED_FIELDS = {
    "pilot_in_command_role", "spic_role", "picus_role", "line_check_airman_role",
    "line_check_airman_initial_role", "senior_instructor_pic_role",
    "senior_instructor_co_pilot_role", "senior_instructor_observer_role", "dead_head_role", "flight_engineer_role",
    "route_instructor_role", "route_instructor_co_pilot_role", "co_pilot_role",
    "cruise_relief_raw_block", "cruise_relief_co_pilot_credited", "dual_role",
    "flight_instructor_role", "flight_examiner_role", "single_pilot_single_engine",
    "single_pilot_multi_engine", "multi_pilot", "night", "ifr", "cross_country",
    "total_time_of_flight", "total_air_time", "fstd_session", "fstd_instructor_time",
    "fstd_examiner_time", "fstd_senior_instructor_time", "cross_country_distance", "computed_at",
}
# One row of GET /entries as a partner sees it: the shape the Jetlog app gets, with no
# signature, attachment or photo fields, no `entry_source`, none of the flight feed
# columns, and `is_own` added.
ENTRY_ROW_KEYS = {
    "id", "version", "type", "date", "flight_number", "registration", "from", "to",
    "actual_from", "actual_to", "off_blocks", "airborne", "touchdown", "on_blocks",
    "update_flight_data", "derived",
    "ifr", "is_cross_country", "is_completed", "is_bulk", "manual_times", "aircraft_icao_code",
    "takeoffs_and_landings", "approaches", "via_stops", "go_arounds", "passengers_on_board",
    "fuel_planned", "fuel_used", "cargo_on_board", "start_time", "end_time", "fstd_id", "session_type",
    "fstd_takeoffs", "fstd_landings", "is_imported_from_other_logbook", "is_deleted", "remarks",
    "people", "updated_at", "calculated_times", "is_own",
}
DERIVED_KEYS = {"date", "registration", "from", "to", "off_blocks", "airborne", "touchdown", "on_blocks"}
PERSON_ROW_KEYS = {
    "id", "first_name", "last_name", "default_role", "employee_number", "notes",
    "is_imported_from_other_logbook",
}
# Keys that must appear in no response example and in no field list: a partner is never
# shown anything about files, photos or signatures, and a proposal has no `raw_before`.
HIDDEN_KEYS = {
    "signature", "signature_attachment_id", "signature_sha256", "signature_waived",
    "signature_change", "attachment_count", "attachments", "has_photo", "photo",
    "photo_attachment_id", "photo_sha256", "raw_before",
    # Which other integration or import a pilot uses, and the raw flight feed columns.
    "entry_source", "registration_system", "off_blocks_system", "airborne_system",
    "touchdown_system", "on_blocks_system", "system_date", "system_from", "system_to",
}
# What a proposal refuses, and the permission it names.
REFUSED_RESOURCES = {"entry_attachment": "files", "signature_link": "signatures"}
REFUSED_ENTRY_KEYS = {"signature", "signature_attachment_id", "signature_sha256", "signature_waived"}
REFUSED_PERSON_KEYS = {"photo_attachment_id", "photo_sha256"}
# `before` and `after` of an entry in a preview item.
PREVIEW_ENTRY_KEYS = {
    "id", "type", "flight_number", "date", "registration", "from", "to", "off_blocks",
    "airborne", "touchdown", "on_blocks", "is_cross_country", "remarks", "is_deleted", "people",
}
PLACE_ROW_KEYS = {
    "id", "code", "icao", "iata", "name", "latitude", "longitude", "country_code", "timezone",
    "kind",
}
AIRCRAFT_ROW_KEYS = {
    "id", "use_system", "aircraft_icao_code", "aircraft_iata_code", "system_aircraft_icao_code",
    "system_aircraft_iata_code", "is_imported_from_other_logbook",
}


def hidden_keys_in(value: object, path: str = "") -> list[str]:
    """Every key of a parsed JSON value, at any depth, that a partner must never be shown."""
    found = []
    if isinstance(value, dict):
        for key, item in value.items():
            if key in HIDDEN_KEYS:
                found.append(f"{path}/{key}")
            found += hidden_keys_in(item, f"{path}/{key}")
    elif isinstance(value, list):
        for i, item in enumerate(value):
            found += hidden_keys_in(item, f"{path}[{i}]")
    return found


def timestamp(where: str, value: object) -> datetime.datetime | None:
    if not isinstance(value, str) or not value.endswith("Z"):
        fail(where, f"{value!r} is not a UTC timestamp ending in Z")
        return None
    try:
        return datetime.datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        fail(where, f"{value!r} is not an ISO 8601 timestamp")
        return None


def check_data(where: str, resource: str, op: str, data: dict, known_people: set[str]) -> None:
    allowed = {"entry": ENTRY_DATA_KEYS, "person": PERSON_DATA_KEYS, "place": PLACE_DATA_KEYS}[resource]
    refused = {"entry": REFUSED_ENTRY_KEYS, "person": REFUSED_PERSON_KEYS}.get(resource, set())
    for key in data:
        if key in refused:
            fail(where, f"`{key}` is refused in a partner proposal (files and signatures are never available)")
        elif key not in allowed:
            fail(where, f"`{key}` is not a field a partner can set on a {resource}")
    for key, value in data.items():
        limit = 10000 if resource == "person" and key == "notes" else 2000
        if isinstance(value, str) and len(value) > limit:
            fail(where, f"`{key}` is longer than the {limit} characters a proposal allows")
    if resource != "entry":
        return
    if op == "create":
        if data.get("type") != "flight":
            fail(where, "an entry create needs `type: flight`")
        if not DATE.fullmatch(str(data.get("date", ""))):
            fail(where, "an entry create needs a `date` in YYYY-MM-DD form")
        if "registration" in data and not (ENTRY_TIME_KEYS & set(data)):
            fail(where, "a new flight without an actual time is tracked, so a registration on it is refused")
    elif data.get("type", "flight") != "flight":
        fail(where, "an update cannot change `type`")
    if "date" in data and not DATE.fullmatch(str(data["date"])):
        fail(where, "`date` must be YYYY-MM-DD")
    for key in ENTRY_TIME_KEYS & set(data):
        if not CLOCK.fullmatch(str(data[key])):
            fail(where, f"`{key}` must be HH:MM")
    for key in ("from", "to"):
        if key in data and not re.fullmatch(r"[A-Z]{4}", str(data[key])):
            fail(where, f"`{key}` must be an ICAO code in capital letters")
    for key, value in data.items():
        if key != "people" and isinstance(value, (dict, list)):
            fail(where, f"`{key}` must be a single value")
    if len(data.get("people") or []) > MAX_CREW:
        fail(where, f"a proposal carries at most {MAX_CREW} crew members per flight")
    for item in data.get("people") or []:
        if not isinstance(item, dict) or not set(item) <= {"person_id", "role", "is_deleted"}:
            fail(where, "a crew item has only `person_id`, `role` and `is_deleted`")
            continue
        person_id = item.get("person_id", "")
        if person_id != "SELF" and person_id not in known_people:
            fail(where, f"person_id {person_id!r} is neither SELF, a person of the examples, nor created in this proposal")
        if not item.get("role"):
            fail(where, "a crew item needs a `role`")


def check_proposal(
    where: str, payload: object, known_entries: set[str], known_people: set[str], tracked: set[str]
) -> None:
    if not isinstance(payload, dict) or set(payload) != {"summary", "operations"}:
        fail(where, "a proposal has exactly `summary` and `operations`")
        return
    summary, operations = payload["summary"], payload["operations"]
    if not isinstance(summary, str) or not 0 < len(summary) <= 500:
        fail(where, "`summary` must be 1 to 500 characters")
    if not isinstance(operations, list) or not 1 <= len(operations) <= 200:
        fail(where, "`operations` must hold 1 to 200 operations")
        return
    created_people = {
        op.get("id") for op in operations
        if isinstance(op, dict) and op.get("op") == "create" and op.get("resource") == "person"
    }
    seen = set()
    for i, op in enumerate(operations):
        at = f"{where} operations[{i}]"
        if not isinstance(op, dict) or not set(op) <= OPERATION_FIELDS:
            fail(at, f"an operation has only {sorted(OPERATION_FIELDS)}")
            continue
        kind, resource, record_id, data = op.get("op"), op.get("resource"), op.get("id"), op.get("data")
        if kind not in ("create", "update", "delete"):
            fail(at, "`op` must be create, update or delete")
        if resource in REFUSED_RESOURCES:
            fail(at, f"`{resource}` is refused in a partner proposal (files and signatures are never available)")
            continue
        if resource not in ("entry", "person", "place"):
            fail(at, "`resource` must be entry, person or place")
            continue
        if kind != "create" and not (isinstance(record_id, str) and UUID.fullmatch(record_id)):
            fail(at, "an update or delete needs the `id` of the record")
        if record_id is not None and not (isinstance(record_id, str) and UUID.fullmatch(record_id)):
            fail(at, "`id` must be a UUID")
        if kind in ("update", "delete") and resource == "entry" and record_id not in known_entries:
            fail(at, f"entry {record_id} does not appear in the read examples")
        if record_id is not None:
            if (resource, record_id) in seen:
                fail(at, "the same record appears twice in one proposal")
            seen.add((resource, record_id))
        if kind == "delete" and data is not None:
            fail(at, "a delete has no `data`")
        if kind in ("create", "update"):
            if not isinstance(data, dict) or not data:
                fail(at, "a create or update needs a non-empty `data` object")
            else:
                check_data(at, resource, kind, data, known_people | created_people)
                if data.get("is_deleted") is True and set(data) != {"is_deleted"}:
                    fail(at, "an operation that sets `is_deleted` to true carries no other field")
                if resource == "entry" and kind == "update" and record_id in tracked and FEED_KEYS & set(data):
                    fail(at, f"{sorted(FEED_KEYS & set(data))} follow the flight feed on a tracked flight and are refused")
        if "add_self" in op and not (kind == "create" and resource == "entry" and isinstance(op["add_self"], bool)):
            fail(at, "`add_self` is a boolean on an entry create only")


def check_entry_row(where: str, row: dict) -> None:
    if set(row) != ENTRY_ROW_KEYS:
        fail(where, f"entry keys differ: missing {sorted(ENTRY_ROW_KEYS - set(row))}, extra {sorted(set(row) - ENTRY_ROW_KEYS)}")
        return
    if not UUID.fullmatch(row["id"]) or not DATE.fullmatch(row["date"]):
        fail(where, "id or date is malformed")
    if set(row["derived"]) != DERIVED_KEYS:
        fail(where, "`derived` keys differ from the documented ones")
        return
    for key in ENTRY_TIME_KEYS:
        for value in (row[key], row["derived"][key]):
            if value is not None and not CLOCK_SECONDS.fullmatch(value):
                fail(where, f"`{key}` must be HH:MM:SS")
    if not isinstance(row["is_own"], bool):
        fail(where, "`is_own` is true or false")
    # Without tracking, `derived` is the plain fields. With it, the feed decides, and the
    # plain times of the example are empty.
    if row["update_flight_data"] is False:
        for key in ENTRY_TIME_KEYS | {"registration", "date"}:
            if row["derived"][key] != row[key]:
                fail(where, f"`derived.{key}` must equal `{key}` on a flight that is not tracked")
    elif any(row[key] is not None for key in ENTRY_TIME_KEYS):
        fail(where, "the plain times of a tracked flight in the examples are empty, the feed fills `derived`")
    timestamp(f"{where} updated_at", row["updated_at"])
    for person in row["people"]:
        if set(person) != {"person_id", "role", "is_deleted"}:
            fail(where, "a crew item of an entry has `person_id`, `role` and `is_deleted`")
    calculated = row["calculated_times"]
    if calculated is not None and set(calculated) != CALCULATED_FIELDS:
        fail(where, "`calculated_times` keys differ from the documented ones")


def check_pending_change(where: str, body: dict, requests: dict[str, dict]) -> None:
    if set(body) != {"pending_change"}:
        fail(where, "the body is exactly `{\"pending_change\": {...}}`")
        return
    pc = body["pending_change"]
    if set(pc) != PROPOSAL_FIELDS:
        fail(where, f"proposal keys differ: missing {sorted(PROPOSAL_FIELDS - set(pc))}, extra {sorted(set(pc) - PROPOSAL_FIELDS)}")
        return
    if pc["status"] not in STATUSES:
        fail(where, f"status {pc['status']!r} is not a documented status")
    if pc["client_kind"] != "partner":
        fail(where, "`client_kind` of a partner proposal is `partner`")
    if [op["index"] for op in pc["operations"]] != list(range(len(pc["operations"]))):
        fail(where, "operation indexes must count from 0")
    if len(pc["preview"]) != len(pc["operations"]):
        fail(where, "there must be one preview item per operation")
    for op, item in zip(pc["operations"], pc["preview"]):
        if set(item) != PREVIEW_FIELDS:
            fail(where, "a preview item has index, op, resource, id, before, after and changed_fields")
        elif (item["index"], item["resource"], item["id"]) != (op["index"], op["resource"], op["id"]):
            fail(where, "a preview item must describe the operation with the same index")
        elif item["op"] == "delete" and (item["after"] or {}).get("is_deleted") is not True:
            fail(where, "the `after` of a delete shows `is_deleted: true`")
        if item.get("resource") == "entry":
            for side in ("before", "after"):
                if item.get(side) is not None and set(item[side]) != PREVIEW_ENTRY_KEYS:
                    fail(where, f"an entry `{side}` has the documented display fields only")
        if (item.get("before") is None) != (item.get("op") == "create"):
            fail(where, "`before` is null exactly for a create")
    if set(pc["counts"]) != {"creates", "updates", "deletes"}:
        fail(where, "`counts` has creates, updates and deletes")
    created, expires = timestamp(f"{where} created_at", pc["created_at"]), timestamp(f"{where} expires_at", pc["expires_at"])
    if created and expires and expires - created != datetime.timedelta(hours=24):
        fail(where, "`expires_at` must be 24 hours after `created_at`")
    # `applied` rides on each operation once the proposal is applied, and only then.
    flags = ["applied" in op for op in pc["operations"]]
    if pc["status"] == "applied":
        if not all(flags) or not all(isinstance(op["applied"], bool) for op in pc["operations"]):
            fail(where, "every operation of an applied proposal has `applied: true|false`")
    elif any(flags):
        fail(where, "`applied` appears only on the operations of an applied proposal")
    if pc["status"] == "pending" and pc["decided_at"] is not None:
        fail(where, "a pending proposal has no `decided_at`")
    if pc["status"] == "applied" and (pc["decided_at"] is None or pc["applied_batch_id"] is None):
        fail(where, "an applied proposal has `decided_at` and `applied_batch_id`")
    if pc["decided_at"] is not None:
        timestamp(f"{where} decided_at", pc["decided_at"])
    # The same proposal, as sent and as stored.
    sent = requests.get(pc["summary"])
    if sent is None:
        fail(where, "no curl request in the document has this summary")
        return
    if len(sent["operations"]) != len(pc["operations"]):
        fail(where, "the stored operations differ in number from the request")
        return
    for sent_op, stored in zip(sent["operations"], pc["operations"]):
        for key in ("op", "resource", "data"):
            if sent_op.get(key) != stored.get(key) and not (key == "data" and sent_op.get("op") == "delete"):
                fail(where, f"operation {stored['index']} `{key}` differs from the request")
        if sent_op.get("id") is not None and sent_op["id"] != stored["id"]:
            fail(where, f"operation {stored['index']} `id` differs from the request")


def check_partner_api(document: dict | None, app_id: str) -> None:
    """PARTNER_API.md: every curl is a real route, every body and response has the documented shape."""
    text = (ROOT / PARTNER).read_text()
    where = PARTNER

    # --- The JSON blocks, parsed once. ---
    blocks = []
    for m in re.finditer(r"```json\n(.*?)\n```", text, re.S):
        try:
            blocks.append((m.start(), json.loads(m.group(1))))
        except json.JSONDecodeError as e:
            fail(f"{where} json block at offset {m.start()}", f"invalid JSON: {e}")
        checked["partner_json"] += 1

    known_entries, known_people, tracked = set(), set(), set()
    for _, body in blocks:
        if not isinstance(body, dict):
            continue
        for row in body.get("entries", []) + ([body["entry"]] if "entry" in body else []):
            known_entries.add(row["id"])
            if row.get("update_flight_data") is True:
                tracked.add(row["id"])
        known_people |= {p["id"] for p in body.get("people", [])}
        if "self_person_id" in body:
            known_people.add(body["self_person_id"])

    # --- The curl requests. ---
    covered, requests = set(), {}
    for sh in re.finditer(r"```sh\n(.*?)\n```", text, re.S):
        for cmd in re.split(r"(?m)^(?=curl\b)", sh.group(1)):
            if not cmd.startswith("curl"):
                continue
            at = f"{where} curl at offset {sh.start()}"
            # The walkthrough also calls the token endpoint: a form post, with the client
            # secret in the body and never in a header.
            if re.search(r"https://jetlog\.app/oauth/token(?![\w/])", cmd):
                checked["partner_curl"] += 1
                if not re.search(r"grant_type=(authorization_code|refresh_token)\b", cmd):
                    fail(at, "a token endpoint call needs `grant_type=authorization_code` or `grant_type=refresh_token`")
                if "Authorization:" in cmd:
                    fail(at, "the token endpoint takes the client secret in the body, not in an Authorization header")
                continue
            url_m = re.search(r"https://jetlog\.app/api/partner/v1[^\s\"']*", cmd)
            if not url_m:
                fail(at, "a curl that does not call a partner route")
                continue
            checked["partner_curl"] += 1
            parsed = urllib.parse.urlsplit(url_m.group(0))
            path = parsed.path[len("/api/partner/v1"):]
            template = re.sub(r"^/(entries|changes)/([^/]+)$", r"/\1/:id", path)
            method_m = re.search(r"-X (\w+)", cmd)
            method = method_m.group(1) if method_m else ("POST" if re.search(r"\s-d\s", cmd) else "GET")
            route = (method, template)
            if route not in PARTNER_ROUTES:
                fail(at, f"{method} {path} is not a partner route")
                continue
            covered.add(route)
            if '-H "Authorization: Bearer $ACCESS_TOKEN"' not in cmd:
                fail(at, "a partner route call must send `Authorization: Bearer $ACCESS_TOKEN`")
            if method == "POST" and '-H "Content-Type: application/json"' not in cmd:
                fail(at, "a POST must send `Content-Type: application/json`")
            if template.endswith("/:id") and not UUID.fullmatch(path.rsplit("/", 1)[1]):
                fail(at, "the id in the path must be a UUID")
            query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
            if route == ("GET", "/entries"):
                if not set(query) <= ENTRIES_QUERY:
                    fail(at, f"unknown query parameters {sorted(set(query) - ENTRIES_QUERY)}")
                for key in ("from", "to", "after_date"):
                    if key in query and not DATE.fullmatch(query[key][0]):
                        fail(at, f"`{key}` must be YYYY-MM-DD")
                if ("after_date" in query) != ("after_id" in query):
                    fail(at, "`after_date` and `after_id` go together")
                if "role" in query and "person_id" not in query:
                    fail(at, "`role` only works together with `person_id`")
                if "type" in query and query["type"][0] not in ("flight", "fstd"):
                    fail(at, "`type` is flight or fstd")
                if "limit" in query and not (query["limit"][0].isdigit() and 1 <= int(query["limit"][0]) <= 200):
                    fail(at, "`limit` is 1 to 200")
            elif route == ("GET", "/totals"):
                if not set(query) <= TOTALS_QUERY:
                    fail(at, f"unknown query parameters {sorted(set(query) - TOTALS_QUERY)}")
                for key, values in query.items():
                    if not DATE.fullmatch(values[0]):
                        fail(at, f"`{key}` must be YYYY-MM-DD")
            elif route == ("GET", "/places"):
                if not set(query) <= PLACES_QUERY:
                    fail(at, f"unknown query parameters {sorted(set(query) - PLACES_QUERY)}")
                if "q" in query and len(query["q"][0].encode()) > 255:
                    fail(at, "`q` is at most 255 bytes")
                if "limit" in query and not (query["limit"][0].isdigit() and 1 <= int(query["limit"][0]) <= 1000):
                    fail(at, "`limit` is 1 to 1000")
                if "offset" in query and not query["offset"][0].isdigit():
                    fail(at, "`offset` is 0 or more")
            elif query:
                fail(at, f"{path} takes no query parameters")
            body_m = re.search(r"-d '(.*?)'", cmd, re.S)
            if method == "GET" and body_m:
                fail(at, "a GET has no body")
            if route == ("POST", "/changes"):
                if not body_m:
                    fail(at, "a proposal needs a body")
                    continue
                try:
                    payload = json.loads(body_m.group(1))
                except json.JSONDecodeError as e:
                    fail(at, f"invalid JSON body: {e}")
                    continue
                check_proposal(at, payload, known_entries, known_people, tracked)
                requests[payload.get("summary")] = payload
    for route in sorted(set(PARTNER_ROUTES) - covered - {("POST", "/import")}):
        fail(where, f"no curl example for {route[0]} {route[1]}")

    # --- The responses. ---
    for offset, body in blocks:
        at = f"{where} json block at offset {offset}"
        if not isinstance(body, dict):
            fail(at, "a response is a JSON object")
        elif "pending_change" in body:
            check_pending_change(at, body, requests)
        elif set(body) == {"operations"}:
            ops = body["operations"]
            if not all(isinstance(op.get("applied"), bool) for op in ops) or len({op["applied"] for op in ops}) != 2:
                fail(at, "the partial approval example shows operations with `applied` true and false")
        elif "missing_scopes" in body:
            missing = body["missing_scopes"]
            quoted = ", ".join(f'"{s}"' for s in missing)
            if body.get("error") != "insufficient_scope" or not missing or not set(missing) <= {"files", "signatures"}:
                fail(at, "a refusal is `insufficient_scope` and names files and/or signatures")
            if body.get("message") != f"Connected apps never get the {quoted} permission. Nothing was changed.":
                fail(at, "the refusal message must be the one Jetlog sends")
        elif "entries" in body:
            rows, page = body["entries"], body.get("pagination", {})
            for i, row in enumerate(rows):
                check_entry_row(f"{at} entries[{i}]", row)
            if set(page) != {"limit", "has_more", "next_cursor"}:
                fail(at, "`pagination` has limit, has_more and next_cursor")
            elif page["has_more"] != (page["next_cursor"] is not None):
                fail(at, "`next_cursor` is set exactly when `has_more` is true")
            elif page["next_cursor"] and rows and page["next_cursor"] != {"date": rows[-1]["derived"]["date"], "id": rows[-1]["id"]}:
                fail(at, "`next_cursor` must point at the last entry of the page")
        elif "entry" in body:
            check_entry_row(at, body["entry"])
        elif "people" in body:
            for person in body["people"]:
                if set(person) != PERSON_ROW_KEYS:
                    fail(at, "a person row has the documented keys only")
        elif "places" in body:
            if set(body) != {"places", "limit", "offset", "next_offset"}:
                fail(at, "`GET /places` has places, limit, offset and next_offset")
            for place in body["places"]:
                if set(place) != PLACE_ROW_KEYS:
                    fail(at, "a place row has the documented keys only")
                elif place["code"] != (place["icao"] or place["iata"] or place["code"]):
                    fail(at, "the code of an official airport is its icao, else its iata")
        elif "aircraft" in body:
            for plane in body["aircraft"]:
                if set(plane) != AIRCRAFT_ROW_KEYS:
                    fail(at, "an aircraft row has the documented keys only")
        elif "totals" in body:
            cov = body.get("coverage", {})
            if set(cov) != {"total", "computed", "pending", "failed"} or cov["computed"] + cov["pending"] + cov["failed"] != cov["total"]:
                fail(at, "`coverage` must add up: computed + pending + failed = total")
            if body["totals"].get("entry_count") != cov.get("computed"):
                fail(at, "`entry_count` is the number of computed flights")
        elif "access_token" in body:
            if (body.get("token_type"), body.get("expires_in")) != ("Bearer", 3600) or body.get("scope") not in LEVELS:
                fail(at, "a token response is Bearer, 3600 seconds, and one of the two levels")
        elif "user_id" in body:
            if set(body) != {"user_id", "self_person_id"}:
                fail(at, "`GET /me` is exactly `user_id` and `self_person_id`")
            elif not UUID.fullmatch(body["user_id"]) or body["self_person_id"] != body["user_id"]:
                fail(at, "`self_person_id` is the pilot's own id")
        elif body.get("error") == "payload_too_large":
            if set(body) != {"error", "max_bytes"} or body["max_bytes"] not in BODY_LIMITS.values():
                fail(at, f"a too large body answers `payload_too_large` with `max_bytes` of one of {sorted(BODY_LIMITS.values())}")
        elif "error" in body:
            err = body["error"]
            if not (isinstance(err, str) or (isinstance(err, dict) and "message" in err)):
                fail(at, "an error body is `{\"error\": \"code\"}` or `{\"error\": {\"message\": ...}}`")
            for item in (err.get("errors", []) if isinstance(err, dict) else []):
                if set(item) != {"index", "field", "message"}:
                    fail(at, "an error item has `index`, `field` and `message`")
                elif not any(pattern.fullmatch(item["message"]) for pattern in REFUSAL_PATTERNS):
                    fail(at, f"the message {item['message']!r} is not one Jetlog sends")
        else:
            fail(at, "a json block of a kind the validator does not know")
        for path in hidden_keys_in(body):
            fail(at, f"{path} is a signature, attachment, photo or raw_before field a partner never sees")

    # --- The tables agree with the constants above. ---
    def section(heading: str) -> str:
        found = re.search(rf"^#+ {re.escape(heading)}\n(.*?)(?=^#+ |\Z)", text, re.S | re.M)
        if not found:
            fail(where, f"no section called {heading!r}")
        return found.group(1) if found else ""

    def table_keys(heading: str) -> set[str]:
        """Every backticked name in the first column of the first table of a section."""
        keys: set[str] = set()
        table = re.search(r"^\| .*\n\| :--.*\n((?:\| .*\n?)+)", section(heading), re.M)
        for row in re.finditer(r"^\| (.+?) \|", table.group(1) if table else "", re.M):
            keys |= set(re.findall(r"`([^`]+)`", row.group(1)))
        return keys

    routes_doc = {}
    for key in table_keys("The routes"):
        method, path = key.split(" ", 1)
        scope = re.search(rf"^\| `{re.escape(key)}` \| `(\w+)` \|", section("The routes"), re.M)
        routes_doc[(method, path)] = scope.group(1) if scope else None
    if routes_doc != PARTNER_ROUTES:
        fail(where, f"the routes table differs from the validator: {sorted(set(routes_doc.items()) ^ set(PARTNER_ROUTES.items()), key=str)}")
    if table_keys("Statuses") != STATUSES:
        fail(where, f"the statuses table differs from the validator: {sorted(table_keys('Statuses') ^ STATUSES)}")
    for heading, expected, label in (
        ("The operations format", OPERATION_FIELDS, "operation fields"),
        ("Fields of a flight", ENTRY_DATA_KEYS, "flight fields"),
        ("Fields of a crew member", PERSON_DATA_KEYS, "crew member fields"),
        ("GET /entries", ENTRIES_QUERY, "GET /entries parameters"),
    ):
        documented = table_keys(heading)
        if documented != expected:
            fail(where, f"the {label} table differs from the validator: {sorted(documented ^ expected)}")

    # --- The prose agrees with what a partner is and is not shown. ---
    refused_section = section("What a proposal cannot contain")
    outside = text.replace(refused_section, "")
    for name in sorted(HIDDEN_KEYS):
        if re.search(rf"`{re.escape(name)}`", outside):
            fail(where, f"`{name}` is mentioned outside the list of refused keys, but a partner never sees or sends it")
    refused_doc = set(re.findall(r"`([a-z0-9_]+)`", "\n".join(l for l in refused_section.splitlines() if l.startswith("| "))))
    refused_doc -= {"resource", "data", "entry", "person", "files", "signatures"}
    if refused_doc != set(REFUSED_RESOURCES) | REFUSED_ENTRY_KEYS | REFUSED_PERSON_KEYS:
        fail(where, f"the refused table differs from the validator: {sorted(refused_doc ^ (set(REFUSED_RESOURCES) | REFUSED_ENTRY_KEYS | REFUSED_PERSON_KEYS))}")

    access = section("Who may call a route")
    positions = [access.find(code) for code in ("invalid_token", "insufficient_scope", "integration_disabled", "insufficient_access")]
    if -1 in positions or positions != sorted(positions):
        fail(where, "the access checks must list invalid_token, insufficient_scope, integration_disabled and insufficient_access, in that order")
    rates = section("Rate limits")
    rate_rows = {
        match.group(1): match.group(2).strip()
        for match in re.finditer(r"^\| (.+?) \| .*? \| (Connection|Pilot) \|$", rates, re.M)
    }
    poll = [routes for routes in rate_rows if "`GET /changes/:id`" in routes]
    if len(poll) != 1 or "`GET /entries`" not in poll[0] or rate_rows[poll[0]] != "Connection":
        fail(where, "the status poll shares the per connection read limit, in the same row as the read routes")
    if rate_rows.get("`POST /changes`") != "Connection" or rate_rows.get("`POST /import`") != "Pilot":
        fail(where, "proposals are limited per connection and the import per pilot")
    if re.search(r"not rate limited|never rate limited", text):
        fail(where, "the status poll is rate limited, so no sentence may say it is not")

    limits = section("Limits")
    for needle in (
        f"| Open proposals per connection | {MAX_OPEN_PER_CONNECTION} |",
        f"| Crew members per flight in a proposal | {MAX_CREW} |",
        "| Body of `POST /changes` | 256 KB |",
        "| Body of `POST /import` | 2 MB |",
        "| Operations in one proposal | 200 |",
    ):
        if needle not in limits:
            fail(where, f"the limits table must contain {needle!r}")
    if re.search(r"per pilot", limits) or "20 open" in text or "20 open proposals" in text:
        fail(where, "open proposals are limited per connection to 5, not per pilot to 20")
    if "would change nothing you can see" in text:
        fail(where, "the refusal 'would change nothing you can see' no longer exists, a value is refused when the logbook would show another one")
    for template in REFUSAL_TEMPLATES:
        needle = template.replace("{key}", "").replace("{resource}", "")
        if needle.strip() and needle.split("{")[0].strip() not in text:
            fail(where, f"the document must show the refusal message {template!r}")

    flat = {"GET /entries", "GET /entries/:id", "GET /totals"}
    for row in re.finditer(r"^\| `(GET|POST) (/[^`]*)` \| `(\d{3})` \| `(\{.*?\})` \|", section("Errors per route"), re.M):
        route, status, shown = f"{row.group(1)} {row.group(2)}", row.group(3), row.group(4)
        if route in flat and not shown.startswith('{"error":"'):
            fail(where, f"{route} answers with a flat error body, not {shown}")
        if route in ("POST /changes", "GET /changes/:id"):
            flat_answer = status in ("401", "403") or "payload_too_large" in shown
            if status == "403" and '"missing_scopes"' not in shown:
                fail(where, "the 403 of POST /changes is the flat refusal with `missing_scopes`")
            if status == "413" and "payload_too_large" in shown and f'"max_bytes":{BODY_LIMITS[route]}' not in shown:
                fail(where, f"the 413 of {route} names {BODY_LIMITS[route]} bytes")
            if not flat_answer and not shown.startswith('{"error":{'):
                fail(where, f"{route} answers with a nested error body, not {shown}")
            if flat_answer and not shown.startswith('{"error":"'):
                fail(where, f"{route} answers {status} with a flat error body, not {shown}")
        if route == "POST /import" and status == "413" and f'"max_bytes":{BODY_LIMITS[route]}' not in shown:
            fail(where, f"the 413 of {route} names {BODY_LIMITS[route]} bytes")

    # --- The authorization request and the level names agree with GETTING_STARTED.md. ---
    for sh in re.finditer(r"```sh\n(.*?)\n```", text, re.S):
        block = sh.group(1)
        for key, expected in (
            ("client_id", {app_id}),
            ("redirect_uri", set(document["redirect_uris"]) if document else set()),
            ("resource", {RESOURCE}),
            ("scope", LEVELS),
        ):
            for raw in re.findall(rf"[?&\"\s]{key}=([^&\"\s]+)", block):
                value = urllib.parse.unquote(raw)
                if value not in expected:
                    fail(f"{where} sh block at offset {sh.start()}", f"{key}={value} does not match GETTING_STARTED.md / the two levels")


def check_registration() -> None:
    """A new app registers in the developer console. Mailing the URL of a metadata
    document is only right for a partner that already uses the key pair, and no document
    calls an app or its host verified."""
    for name in ALL_DOCS:
        text = (ROOT / name).read_text()
        if re.search(r"\b(send|email|mail)\b[^.\n]{0,100}\b(URL|address)\b[^.\n]{0,100}support@jetlog\.app", text, re.I):
            fail(name, "tells a developer to mail the URL of the metadata document to support@jetlog.app; a new app registers in the developer console")
        if re.search(r"say so in the (same )?email", text, re.I):
            fail(name, "whole-logbook access is requested in the developer console, not by email")
        if re.search(r"\bverified\b", text, re.I):
            fail(name, "no document calls an app or its host verified (an app is registered with Jetlog under its name)")
        if "No shared secret" in text:
            fail(name, "an app can have a client secret, so no document says the token route has no shared secret")
    for name in ("README.md", GETTING_STARTED, PARTNER):
        if "https://jetlog.app/developers/console" not in (ROOT / name).read_text():
            fail(name, "must point to the developer console, https://jetlog.app/developers/console")
    start = (ROOT / GETTING_STARTED).read_text()
    migration = (ROOT / MIGRATION).read_text()
    for needle in (
        "https://jetlog.app/developers", "jetlog_developer", "Registered with Jetlog under this name",
        "app id", "in development", "Confirm with an emailed code", "valid for 10 minutes",
        "Developer Terms", "https://jetlog.app/developers/terms",
    ):
        if needle not in start:
            fail(GETTING_STARTED, f"the registration step must mention {needle!r}")
    # The sentence that tells an app registered with a metadata document that its client_id is the
    # document's address, in the place where registration is explained.
    registration = re.search(r"^### 1\. Register your app\n(.*?)(?=^### )", start, re.S | re.M)
    if not registration or not re.search(r"registered with a metadata document uses the document's address as its `client_id`", registration.group(1)):
        fail(GETTING_STARTED, "step 1 must say that an app registered with a metadata document uses the document's address as its `client_id`")
    # An app registered with the form gets an id `jetlog_app_` plus 43 base64url characters, and
    # every example shows the same one.
    seen = set()
    for name in ALL_DOCS:
        for app_id in re.findall(r"jetlog_app_[A-Za-z0-9_-]*", (ROOT / name).read_text()):
            seen.add(app_id)
            if not re.fullmatch(APP_ID_RE, app_id):
                fail(name, f"the app id {app_id!r} must be jetlog_app_ plus 43 base64url characters")
    if len(seen) != 1:
        fail("global", f"the docs must show one sample app id, found {len(seen)}: {sorted(seen)}")
    # An app with a client secret keeps its refresh token, so no document may say that a refresh always replaces it.
    for name in ALL_DOCS:
        text = (ROOT / name).read_text()
        for stale in ("replaced on every use", "good for one refresh", "Every refresh replaces the refresh token"):
            if stale in text:
                fail(name, f"{stale!r} is only true for an app without a client secret")
    if not re.search(r"existing[^.\n]{0,80}registration", migration):
        fail(MIGRATION, "a key pair partner asks Jetlog to link its document to its existing registration, and the guide must say so")
    if "already uses the key pair" not in migration:
        fail(MIGRATION, "the linking of an existing registration is for a partner that already uses the key pair, and the guide must say so")
    if re.search(r"\bkey pair\b", start) and not re.search(r"\[MIGRATION\.md\]", start):
        fail(GETTING_STARTED, "a mention of the key pair must point to MIGRATION.md")


def check_split() -> None:
    """The getting started guide holds the steps of the token route and the migration guide holds
    only what is specific to moving from the key pair: no heading is in both, the migration guide
    sends its reader to the steps, and the README sends new integrations to the right guide."""
    start_headings = {h for _, h in headings_of((ROOT / GETTING_STARTED).read_text())}
    migration_headings = {h for _, h in headings_of((ROOT / MIGRATION).read_text())}
    for heading in sorted(start_headings & migration_headings):
        fail("split", f"the heading {heading!r} is in both {GETTING_STARTED} and {MIGRATION}")
    migration = (ROOT / MIGRATION).read_text()
    if f"]({GETTING_STARTED}" not in migration:
        fail(MIGRATION, f"must link to {GETTING_STARTED} for the steps of the token route")
    for heading in ("Register your app", "Exchange the code", "Refresh the access token", "Disconnect"):
        if any(h.endswith(heading) for h in migration_headings):
            fail(MIGRATION, f"the step {heading!r} belongs in {GETTING_STARTED}")
    readme = (ROOT / "README.md").read_text()
    for target in (GETTING_STARTED, MIGRATION):
        if f"]({target}" not in readme:
            fail("README.md", f"must point to {target}")


for name in ALL_DOCS:
    doc_text = (ROOT / name).read_text()
    check_auth_blocks(name, doc_text, headings_of(doc_text))
check_registration()
check_split()
check_partner_api(*check_getting_started())
check_anchors()

# --- Global invariants: every curl body and every link found anywhere should
# have been claimed by exactly one pairing above. A leftover count here means
# something drifted past the per-example checks (e.g. two links in a gap,
# each individually "valid" JSON, silently averaging out). ---
if checked["curl_matched"] != checked["curl"]:
    fail(
        "global",
        f"{checked['curl']} curl bodies found but only {checked['curl_matched']} "
        "paired to a JSON block (orphan curl body?)",
    )
if checked["links_matched"] != checked["deeplink"]:
    fail(
        "global",
        f"{checked['deeplink']} deeplink/link occurrences found but only "
        f"{checked['links_matched']} paired 1:1 with a JSON block (orphan or "
        "unmatched link?)",
    )

total = (
    checked["json"] + checked["curl"] + checked["start_curl"] + checked["deeplink"]
    + checked["partner_curl"] + checked["partner_json"]
)
if (
    checked["auth_blocks"] == 0 or checked["anchors"] == 0 or checked["start_curl"] == 0
    or checked["partner_curl"] == 0 or checked["partner_json"] == 0
):
    fail("global", "the URL, header and anchor checks found nothing to check")
if errors:
    print(f"✗ {len(errors)} problem(s) in {total} example(s):\n")
    for e in errors:
        print(f"  - {e}")
    sys.exit(1)

print(
    f"✓ {total} examples valid "
    f"({checked['json']} json, {checked['curl']} curl, {checked['deeplink']} deeplink/link, "
    f"{checked['links_matched']} links matched to their JSON block, "
    f"{checked['curl_matched']} curl bodies matched to their JSON block; "
    f"{checked['partner_curl']} partner API curls and {checked['partner_json']} responses in {PARTNER}; "
    f"{checked['auth_blocks']} sh blocks checked for URL and header, {checked['anchors']} heading links resolved)"
)
