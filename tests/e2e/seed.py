#!/usr/bin/env python3
"""Idempotently seed the TREK + Pocket ID E2E stack.

Run after ``docker compose up -d --wait``. Writes every credential the tests
need to ``tests/e2e/.state.json`` (gitignored).

Layout of the seeded world:

* TREK admin (password login) enables the addons the integration reads.
* Pocket ID gets a user ``ssouser`` and an OIDC client for TREK. That user
  signs in to TREK through SSO, which auto-registers TREK user "SsoUser".
* The SSO user owns all travel data (current, upcoming and past trip, bucket
  list) and the integration credentials (REST API keys, OAuth machine client),
  because that is the account a Home Assistant user would link. The admin owns
  a second machine client so a client-credentials entry for another TREK user
  can stay configured next to the SSO user's OAuth entry.
* Seeded flights carry their airports as route endpoints with coordinates,
  which TREK returns over MCP only (the transport points on the trip map).
* The admin is added as a second traveller on the current trip, and invites
  the SSO user to throwaway trips so that user has unread notifications.

Trip dates are relative to the day of seeding in Home Assistant's time zone.
On a later day the trips are recreated automatically; pass ``--reset`` to
force that.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from typing import Any

from e2elib import (
    OIDC_CLIENT_ID,
    OIDC_CLIENT_SECRET,
    POCKET_ID_URL,
    SSO_EMAIL,
    SSO_USERNAME,
    TREK_ADMIN_EMAIL,
    TREK_ADMIN_PASSWORD,
    TREK_URL,
    Client,
    check,
    ha_today,
    load_state,
    pocket_id_admin,
    save_state,
    trek_login,
    trek_sso_login,
)

ADDONS = ("mcp", "packing", "budget", "atlas", "collab")
API_SCOPES = [
    "trips",
    "days",
    "places",
    "notes",
    "reservations",
    "accommodations",
    "travellers",
    "bucket-list",
    "stats",
]
READ_SCOPES = [
    "trips:read",
    "places:read",
    "atlas:read",
    "packing:read",
    "todos:read",
    "budget:read",
    "reservations:read",
    "collab:read",
    "notifications:read",
    "vacay:read",
    "journey:read",
    "weather:read",
    "geo:read",
    "settings:read",
]
FULL_KEY_NAME = "hatrek-e2e full"
NARROW_KEY_NAME = "hatrek-e2e stats-only"
MACHINE_CLIENT_NAME = "hatrek-e2e machine"
# Owned by the admin, so its entry has a different unique ID (<url>#<sub>)
# from the SSO user's OAuth entry and both can stay configured.
ADMIN_MACHINE_CLIENT_NAME = "hatrek-e2e admin machine"
NOTIFICATION_TRIP_TITLE = "E2E notification carrier"
UNREAD_NOTIFICATIONS = 2
HA_REDIRECT_URI = "http://127.0.0.1:18123/auth/external/callback"
# Airport positions for the seeded flights' route endpoints, which TREK only
# returns over MCP (the transport points on the trip map). TREK replaces them
# with its own airport database position and names them "<city> (<code>)".
AIRPORTS = {
    "AMS": ("Amsterdam Airport Schiphol", 52.3105, 4.7683),
    "LIS": ("Lisbon Humberto Delgado Airport", 38.7742, -9.1342),
    "NRT": ("Narita International Airport", 35.7720, 140.3929),
    "FCO": ("Rome Fiumicino Airport", 41.8003, 12.2389),
}
TRIP_TITLES = {
    "current": "E2E Lisbon city break",
    "upcoming": "E2E Japan spring trip",
    "past": "E2E Rome long weekend",
}


def log(msg: str) -> None:
    print(f"[seed] {msg}", flush=True)


# --- Pocket ID


def seed_pocket_id() -> dict[str, Any]:
    admin = pocket_id_admin()
    users = check(
        admin.get(f"{POCKET_ID_URL}/api/admin/users?search={SSO_USERNAME}"), 200
    )["data"]
    user = next((u for u in users if u["username"] == SSO_USERNAME), None)
    if user is None:
        user = check(
            admin.post(
                f"{POCKET_ID_URL}/api/admin/users",
                json_body={
                    "username": SSO_USERNAME,
                    "email": SSO_EMAIL,
                    "emailVerified": True,
                    "firstName": "Sso",
                    "lastName": "User",
                    "displayName": "Sso User",
                    "isAdmin": False,
                },
            ),
            201,
        )
        log(f"pocket-id: created user {SSO_USERNAME}")

    client_body = {
        "name": "TREK E2E",
        "callbackURLs": [f"{TREK_URL}/api/auth/oidc/callback"],
        "isPublic": False,
        "pkceEnabled": True,
        "skipConsent": True,
    }
    existing = admin.get(f"{POCKET_ID_URL}/api/admin/clients/{OIDC_CLIENT_ID}")
    if existing.status == 200:
        check(
            admin.put(
                f"{POCKET_ID_URL}/api/admin/clients/{OIDC_CLIENT_ID}",
                json_body=client_body,
            ),
            200,
        )
        secrets = existing.json().get("credentials", {}).get("secrets", [])
    else:
        check(
            admin.post(
                f"{POCKET_ID_URL}/api/admin/clients",
                json_body={"id": OIDC_CLIENT_ID, **client_body},
            ),
            201,
        )
        secrets = []
        log(f"pocket-id: created OIDC client {OIDC_CLIENT_ID}")
    # Pocket ID auto-creates a random secret; TREK's env carries the fixed one.
    if not any(s.get("prefix") == OIDC_CLIENT_SECRET[:4] for s in secrets):
        check(
            admin.post(
                f"{POCKET_ID_URL}/api/admin/clients/{OIDC_CLIENT_ID}/secrets",
                json_body={"secret": OIDC_CLIENT_SECRET},
            ),
            201,
        )
        log("pocket-id: registered fixed client secret")
    return {
        "user_id": user["id"],
        "username": SSO_USERNAME,
        "email": SSO_EMAIL,
        "oidc_client_id": OIDC_CLIENT_ID,
    }


# --- TREK admin


def seed_admin(admin: Client) -> None:
    addons = check(admin.get(f"{TREK_URL}/api/admin/addons"), 200)["addons"]
    for addon in addons:
        if addon["id"] in ADDONS and not addon["enabled"]:
            check(
                admin.put(
                    f"{TREK_URL}/api/admin/addons/{addon['id']}",
                    json_body={"enabled": True},
                ),
                200,
            )
            log(f"trek: enabled addon {addon['id']}")


# --- trips


def trip_specs(today: dt.date) -> list[dict[str, Any]]:
    d = dt.timedelta
    return [
        {
            "key": "current",
            "title": TRIP_TITLES["current"],
            "description": "Seeded trip that is in progress today.",
            "start": today - d(days=2),
            "end": today + d(days=3),
            "currency": "EUR",
            "places": [
                (
                    "Belem Tower",
                    "Av. Brasilia, 1400-038 Lisboa",
                    38.6916,
                    -9.2160,
                    0,
                    "10:00",
                    "11:30",
                ),
                (
                    "Time Out Market",
                    "Av. 24 de Julho 49, Lisboa",
                    38.7069,
                    -9.1459,
                    0,
                    "13:00",
                    "14:00",
                ),
                (
                    "Sao Jorge Castle",
                    "R. de Santa Cruz do Castelo, Lisboa",
                    38.7139,
                    -9.1335,
                    2,
                    "09:30",
                    "11:00",
                ),
                (
                    "LX Factory",
                    "R. Rodrigues de Faria 103, Lisboa",
                    38.7036,
                    -9.1786,
                    2,
                    "15:00",
                    None,
                ),
                (
                    "Sintra Pena Palace",
                    "Estrada da Pena, Sintra",
                    38.7876,
                    -9.3906,
                    3,
                    "10:00",
                    "13:00",
                ),
                (
                    "Pasteis de Belem",
                    "R. de Belem 84-92, Lisboa",
                    38.6975,
                    -9.2032,
                    None,
                    None,
                    None,
                ),
            ],
            "hotel": (
                "Hotel Avenida Palace",
                "R. 1 de Dezembro 123, Lisboa",
                38.7140,
                -9.1413,
            ),
            "flights": [
                {
                    "title": "KL1691 AMS to LIS",
                    "day": 0,
                    "time": "07:05",
                    "end": "09:00",
                    "meta": ("KLM", "KL1691", "AMS", "LIS"),
                    "confirmation": "KLM7Q2",
                },
                {
                    "title": "KL1694 LIS to AMS",
                    "day": -1,
                    "time": "18:40",
                    "end": "22:30",
                    "meta": ("KLM", "KL1694", "LIS", "AMS"),
                    "confirmation": "KLM7Q2",
                },
            ],
            "extra_reservations": [
                {
                    "title": "Dinner at Cervejaria Ramiro",
                    "type": "restaurant",
                    "day": 2,
                    "time": "20:00",
                    "location": "Av. Almirante Reis 1, Lisboa",
                    "status": "confirmed",
                    "confirmation": "RAMIRO-42",
                },
                {
                    "title": "Fado show tickets",
                    "type": "event",
                    "day": None,
                    "time": None,
                    "location": "Alfama",
                    "status": "pending",
                    "confirmation": "",
                },
            ],
            "budget": [
                ("Flights AMS-LIS return", "transport", 286.40, "EUR"),
                ("Hotel Avenida Palace", "accommodation", 742.00, "EUR"),
                ("Sintra day tour", "activities", 95.00, "USD"),
                ("Dinner at Ramiro", "food", 88.50, "EUR"),
            ],
            "packing": [
                ("Passport", "documents", True, 1),
                ("Phone charger", "electronics", True, 1),
                ("Sunscreen", "toiletries", False, 1),
                ("Walking shoes", "clothing", True, 1),
                ("Rain jacket", "clothing", False, 1),
            ],
            "todos": [
                (
                    "Check in online for return flight",
                    3,
                    1,
                    "Opens 30h before departure",
                ),
                ("Buy Viva Viagem card", 0, 2, ""),
                ("Book Sintra train", 1, 3, "Rossio station"),
            ],
            "day_titles": {
                0: "Arrival and Belem",
                2: "Castle and LX Factory",
                3: "Sintra",
            },
            "notes": [
                (0, "Pick up the Lisboa Card at the airport", "09:30"),
                (3, "Train from Rossio every 20 min", "08:45"),
            ],
            "members": [TREK_ADMIN_EMAIL],
        },
        {
            "key": "upcoming",
            "title": TRIP_TITLES["upcoming"],
            "description": "Seeded trip that starts in a few weeks.",
            "start": today + d(days=40),
            "end": today + d(days=49),
            "currency": "JPY",
            "places": [
                (
                    "Senso-ji",
                    "2-3-1 Asakusa, Taito City, Tokyo",
                    35.7148,
                    139.7967,
                    1,
                    "09:00",
                    "10:30",
                ),
                (
                    "Shibuya Crossing",
                    "Shibuya City, Tokyo",
                    35.6595,
                    139.7005,
                    1,
                    "18:00",
                    None,
                ),
                (
                    "Fushimi Inari",
                    "68 Fukakusa Yabunouchicho, Kyoto",
                    34.9671,
                    135.7727,
                    5,
                    "07:30",
                    "10:00",
                ),
                (
                    "teamLab Planets",
                    "6 Chome-1-16 Toyosu, Tokyo",
                    35.6492,
                    139.7898,
                    None,
                    None,
                    None,
                ),
            ],
            "hotel": (
                "Park Hyatt Tokyo",
                "3-7-1-2 Nishi Shinjuku, Tokyo",
                35.6856,
                139.6909,
            ),
            "flights": [
                {
                    "title": "KL861 AMS to NRT",
                    "day": 0,
                    "time": "14:40",
                    "end": "09:55",
                    "end_day": 1,
                    "meta": ("KLM", "KL861", "AMS", "NRT"),
                    "confirmation": "JPN8X1",
                },
            ],
            "extra_reservations": [
                {
                    "title": "Shinkansen Tokyo to Kyoto",
                    "type": "train",
                    "day": 4,
                    "time": "08:00",
                    "location": "Tokyo Station",
                    "status": "confirmed",
                    "confirmation": "JR-5521",
                },
            ],
            "budget": [
                ("Flights AMS-NRT return", "transport", 1240.00, "EUR"),
                ("JR Pass 7 days", "transport", 50000, "JPY"),
                ("Park Hyatt Tokyo", "accommodation", 420000, "JPY"),
            ],
            "packing": [
                ("Passport", "documents", False, 1),
                ("Pocket wifi voucher", "electronics", False, 1),
                ("Travel adapter type A", "electronics", True, 2),
            ],
            "todos": [
                ("Exchange yen", -5, 2, ""),
                ("Reserve teamLab tickets", -10, 1, "Sells out"),
            ],
            "day_titles": {0: "Departure", 1: "Tokyo arrival", 5: "Kyoto shrines"},
            "notes": [(1, "Suica on the phone wallet", "10:30")],
            "members": [],
        },
        {
            "key": "past",
            "title": TRIP_TITLES["past"],
            "description": "Seeded trip that already happened.",
            "start": today - d(days=75),
            "end": today - d(days=72),
            "currency": "EUR",
            "places": [
                (
                    "Colosseum",
                    "Piazza del Colosseo, Roma",
                    41.8902,
                    12.4922,
                    0,
                    "10:00",
                    "12:00",
                ),
                (
                    "Trevi Fountain",
                    "Piazza di Trevi, Roma",
                    41.9009,
                    12.4833,
                    1,
                    "21:00",
                    None,
                ),
            ],
            "hotel": ("Hotel Artemide", "Via Nazionale 22, Roma", 41.9003, 12.4938),
            "flights": [
                {
                    "title": "AZ109 AMS to FCO",
                    "day": 0,
                    "time": "06:50",
                    "end": "09:05",
                    "meta": ("ITA Airways", "AZ109", "AMS", "FCO"),
                    "confirmation": "ROM9AZ",
                },
            ],
            "extra_reservations": [],
            "budget": [
                ("Hotel Artemide", "accommodation", 510.00, "EUR"),
                ("Vatican museums", "activities", 70.00, "USD"),
            ],
            "packing": [("Passport", "documents", True, 1)],
            "todos": [("Write a review", 4, 0, "")],
            "day_titles": {0: "Ancient Rome"},
            "notes": [],
            "members": [],
        },
    ]


def day_index(days: list[dict[str, Any]], idx: int) -> dict[str, Any]:
    return days[idx] if idx >= 0 else days[len(days) + idx]


def flight_endpoints(
    fl: dict[str, Any], dep: dict[str, Any], arr: dict[str, Any]
) -> list[dict[str, Any]]:
    """The ``from`` and ``to`` airports of a seeded flight, with coordinates."""
    _, _, frm, to = fl["meta"]
    ends = (("from", frm, dep["date"], fl["time"]), ("to", to, arr["date"], fl["end"]))
    return [
        {
            "role": role,
            "sequence": seq,
            "name": AIRPORTS[code][0],
            "code": code,
            "lat": AIRPORTS[code][1],
            "lng": AIRPORTS[code][2],
            "local_date": day,
            "local_time": hhmm,
        }
        for seq, (role, code, day, hhmm) in enumerate(ends)
    ]


def ensure_flight_endpoints(user: Client, spec: dict[str, Any], tid: int) -> None:
    """Add route endpoints to flights of a trip seeded before they existed."""
    base = f"{TREK_URL}/api/trips/{tid}"
    days = sorted(
        check(user.get(f"{base}/days"), 200)["days"], key=lambda x: x["day_number"]
    )
    flights = {fl["title"]: fl for fl in spec["flights"]}
    for res in check(user.get(f"{base}/reservations"), 200)["reservations"]:
        fl = flights.get(res["title"])
        if fl is None or res.get("endpoints"):
            continue
        dep = day_index(days, fl["day"])
        arr = day_index(days, fl.get("end_day", fl["day"]))
        check(
            user.put(
                f"{base}/reservations/{res['id']}",
                json_body={"endpoints": flight_endpoints(fl, dep, arr)},
            ),
            200,
        )
        log(f"trek: added route endpoints to {res['title']!r}")


def create_trip(user: Client, spec: dict[str, Any]) -> int:
    base = f"{TREK_URL}/api/trips"
    trip = check(
        user.post(
            base,
            json_body={
                "title": spec["title"],
                "description": spec["description"],
                "start_date": spec["start"].isoformat(),
                "end_date": spec["end"].isoformat(),
                "currency": spec["currency"],
            },
        ),
    )["trip"]
    tid = trip["id"]
    days = sorted(
        check(user.get(f"{base}/{tid}/days"), 200)["days"],
        key=lambda x: x["day_number"],
    )

    for idx, title in spec["day_titles"].items():
        check(
            user.put(
                f"{base}/{tid}/days/{day_index(days, idx)['id']}",
                json_body={"title": title},
            ),
            200,
        )

    for name, address, lat, lng, day, start, end in spec["places"]:
        body: dict[str, Any] = {
            "name": name,
            "address": address,
            "lat": lat,
            "lng": lng,
            "duration_minutes": 90,
        }
        if start:
            body["place_time"] = start
        if end:
            body["end_time"] = end
        place = check(user.post(f"{base}/{tid}/places", json_body=body))["place"]
        if day is not None:
            check(
                user.post(
                    f"{base}/{tid}/days/{day_index(days, day)['id']}/assignments",
                    json_body={"place_id": place["id"]},
                ),
            )

    for day, text, time in spec["notes"]:
        check(
            user.post(
                f"{base}/{tid}/days/{day_index(days, day)['id']}/notes",
                json_body={"text": text, "time": time},
            )
        )

    # Creating an accommodation also creates its linked "hotel" reservation.
    name, address, lat, lng = spec["hotel"]
    hotel = check(
        user.post(
            f"{base}/{tid}/places",
            json_body={"name": name, "address": address, "lat": lat, "lng": lng},
        ),
    )["place"]
    check(
        user.post(
            f"{base}/{tid}/accommodations",
            json_body={
                "place_id": hotel["id"],
                "start_day_id": days[0]["id"],
                "end_day_id": days[-1]["id"],
                "check_in": "15:00",
                "check_out": "11:00",
                "confirmation": f"HTL-{tid:04d}",
                "notes": "Seeded accommodation",
            },
        ),
    )
    for fl in spec["flights"]:
        dep = day_index(days, fl["day"])
        arr = day_index(days, fl.get("end_day", fl["day"]))
        airline, number, frm, to = fl["meta"]
        check(
            user.post(
                f"{base}/{tid}/reservations",
                json_body={
                    "title": fl["title"],
                    "type": "flight",
                    "day_id": dep["id"],
                    "end_day_id": arr["id"],
                    "reservation_time": f"{dep['date']}T{fl['time']}",
                    "reservation_end_time": f"{arr['date']}T{fl['end']}",
                    "location": f"{frm} -> {to}",
                    "status": "confirmed",
                    "confirmation_number": fl["confirmation"],
                    "metadata": {
                        "airline": airline,
                        "flight_number": number,
                        "departure_airport": frm,
                        "arrival_airport": to,
                    },
                    "endpoints": flight_endpoints(fl, dep, arr),
                },
            ),
        )

    for res in spec["extra_reservations"]:
        body = {
            "title": res["title"],
            "type": res["type"],
            "location": res["location"],
            "status": res["status"],
            "confirmation_number": res["confirmation"],
        }
        if res["day"] is not None:
            day = day_index(days, res["day"])
            body["day_id"] = day["id"]
            body["reservation_time"] = f"{day['date']}T{res['time']}"
        check(user.post(f"{base}/{tid}/reservations", json_body=body))

    for name, category, price, currency in spec["budget"]:
        check(
            user.post(
                f"{base}/{tid}/budget",
                json_body={
                    "name": name,
                    "category": category,
                    "total_price": price,
                    "currency": currency,
                },
            ),
        )

    for name, category, checked, qty in spec["packing"]:
        check(
            user.post(
                f"{base}/{tid}/packing",
                json_body={
                    "name": name,
                    "category": category,
                    "checked": checked,
                    "quantity": qty,
                },
            ),
        )

    for name, due_offset, priority, description in spec["todos"]:
        due = (spec["start"] + dt.timedelta(days=due_offset)).isoformat()
        check(
            user.post(
                f"{base}/{tid}/todo",
                json_body={
                    "name": name,
                    "due_date": due,
                    "priority": priority,
                    "description": description,
                },
            ),
        )

    for identifier in spec["members"]:
        check(user.post(f"{base}/{tid}/members", json_body={"identifier": identifier}))
    return tid


def seed_trips(user: Client, today: dt.date, *, reset: bool) -> dict[str, int]:
    existing = {
        t["title"]: t["id"]
        for t in check(user.get(f"{TREK_URL}/api/trips"), 200)["trips"]
    }
    ids: dict[str, int] = {}
    for spec in trip_specs(today):
        tid = existing.get(spec["title"])
        if tid is not None and reset:
            check(user.delete(f"{TREK_URL}/api/trips/{tid}"), 200)
            log(f"trek: deleted trip {spec['title']!r} ({tid})")
            tid = None
        if tid is None:
            tid = create_trip(user, spec)
            log(f"trek: created {spec['key']} trip {spec['title']!r} ({tid})")
        else:
            ensure_flight_endpoints(user, spec, tid)
        ids[spec["key"]] = tid
    return ids


def seed_bucket_list(user: Client) -> None:
    url = f"{TREK_URL}/api/addons/atlas/bucket-list"
    have = {i["name"] for i in check(user.get(url), 200)["items"]}
    wanted = [
        {
            "name": "Northern lights in Tromso",
            "lat": 69.6492,
            "lng": 18.9553,
            "country_code": "NO",
            "notes": "Winter, ideally February",
            "target_date": "2027-02",
        },
        {
            "name": "Hokkaido powder",
            "lat": 43.0642,
            "lng": 141.3469,
            "country_code": "JP",
            "notes": "",
            "target_date": None,
        },
        {
            "name": "Patagonia W trek",
            "lat": -50.9423,
            "lng": -73.4068,
            "country_code": "CL",
            "notes": "Torres del Paine",
            "target_date": "2028-01",
        },
    ]
    for item in wanted:
        if item["name"] not in have:
            check(
                user.post(
                    url, json_body={k: v for k, v in item.items() if v is not None}
                ),
                200,
                201,
            )
            log(f"trek: bucket-list item {item['name']!r}")


def seed_notifications(admin: Client, user: Client) -> int:
    """Give the SSO user unread in-app notifications (trip invites).

    TREK has no API to post a notification, but inviting someone to a trip
    notifies them, and the notification outlives the trip.
    """
    unread_url = f"{TREK_URL}/api/notifications/in-app/unread-count"
    unread = check(user.get(unread_url), 200)["count"]
    for _ in range(unread, UNREAD_NOTIFICATIONS):
        trip = check(
            admin.post(
                f"{TREK_URL}/api/trips", json_body={"title": NOTIFICATION_TRIP_TITLE}
            )
        )["trip"]
        check(
            admin.post(
                f"{TREK_URL}/api/trips/{trip['id']}/members",
                json_body={"identifier": SSO_EMAIL},
            )
        )
        check(admin.delete(f"{TREK_URL}/api/trips/{trip['id']}"), 200, 204)
        log("trek: sent the SSO user a trip-invite notification")
    return max(unread, UNREAD_NOTIFICATIONS)


# --- credentials


def ensure_api_key(
    user: Client, name: str, scopes: list[str], current: str | None
) -> str:
    if current:
        probe = Client().get(
            f"{TREK_URL}/api/v1/stats", headers={"Authorization": f"Bearer {current}"}
        )
        if probe.status in (200, 403):
            return current
    for tok in check(user.get(f"{TREK_URL}/api/auth/api-tokens"), 200)["tokens"]:
        if tok["name"] == name:
            check(user.delete(f"{TREK_URL}/api/auth/api-tokens/{tok['id']}"), 200, 204)
    token = check(
        user.post(
            f"{TREK_URL}/api/auth/api-tokens",
            json_body={"name": name, "scopes": scopes},
        )
    )
    log(f"trek: created API key {name!r} scopes={scopes}")
    return token["token"]["raw_token"]


def ensure_machine_client(
    user: Client, current: dict[str, Any] | None, name: str = MACHINE_CLIENT_NAME
) -> dict[str, Any]:
    clients = check(user.get(f"{TREK_URL}/api/oauth/clients"), 200)["clients"]
    found = next((c for c in clients if c["name"] == name), None)
    if (
        found
        and current
        and current.get("client_id") == found["client_id"]
        and current.get("client_secret")
    ):
        return current
    if found:
        rotated = check(
            user.post(f"{TREK_URL}/api/oauth/clients/{found['id']}/rotate"), 200, 201
        )
        log(f"trek: rotated {name!r} client secret (unknown locally)")
        return {
            "id": found["id"],
            "client_id": found["client_id"],
            "client_secret": rotated["client_secret"],
        }
    created = check(
        user.post(
            f"{TREK_URL}/api/oauth/clients",
            json_body={
                "name": name,
                "redirect_uris": [HA_REDIRECT_URI],
                "allowed_scopes": READ_SCOPES,
                "allows_client_credentials": True,
            },
        ),
    )
    log(f"trek: created OAuth machine client {name!r}")
    client = created.get("client", created)
    return {
        "id": client["id"],
        "client_id": client["client_id"],
        "client_secret": created.get("client_secret") or client.get("client_secret"),
    }


# --- main


def resume_session(client: Client, token: str | None) -> bool:
    """Reuse a cached TREK session cookie; logins are tightly rate limited."""
    if not token:
        return False
    client.cookies["127.0.0.1"] = {"trek_session": token}
    if client.get(f"{TREK_URL}/api/auth/me").status == 200:
        return True
    client.cookies.clear()
    return False


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--reset", action="store_true", help="delete and recreate the seeded trips"
    )
    args = parser.parse_args()

    state = load_state()
    today = ha_today()
    reset = args.reset or state.get("seeded_on") not in (None, today.isoformat())
    sessions = state.setdefault("sessions", {})

    admin = Client()
    if not resume_session(admin, sessions.get("admin")):
        trek_login(admin)
    seed_admin(admin)
    admin_me = check(admin.get(f"{TREK_URL}/api/auth/me"), 200)["user"]
    sessions["admin"] = admin.cookies["127.0.0.1"]["trek_session"]

    pid = seed_pocket_id()

    user = Client()
    if not resume_session(user, sessions.get("sso_user")):
        trek_sso_login(user)
    me = check(user.get(f"{TREK_URL}/api/auth/me"), 200)["user"]
    sessions["sso_user"] = user.cookies["127.0.0.1"]["trek_session"]
    log(f"trek: signed in through SSO as {me['username']} (id {me['id']})")

    state.update(
        {
            "trek": {
                "url": TREK_URL,
                "admin": {
                    "email": TREK_ADMIN_EMAIL,
                    "password": TREK_ADMIN_PASSWORD,
                    "user_id": admin_me["id"],
                },
                "sso_user": {
                    "user_id": me["id"],
                    "username": me["username"],
                    "email": me["email"],
                },
            },
            "pocket_id": {"url": POCKET_ID_URL, **pid},
            "ha_redirect_uri": HA_REDIRECT_URI,
        },
    )
    save_state(state)

    state["trips"] = seed_trips(user, today, reset=reset)
    state["seeded_on"] = today.isoformat()
    seed_bucket_list(user)
    state["unread_notifications"] = seed_notifications(admin, user)
    save_state(state)

    # Key creation shares TREK's 5-per-15-minutes "login" bucket, so persist
    # after each step to avoid minting replacements on a rerun.
    keys = state.setdefault("api_keys", {"full_scopes": API_SCOPES})
    keys["full"] = ensure_api_key(user, FULL_KEY_NAME, API_SCOPES, keys.get("full"))
    save_state(state)
    keys["stats_only"] = ensure_api_key(
        user, NARROW_KEY_NAME, ["stats"], keys.get("stats_only")
    )
    save_state(state)
    state["oauth_machine_client"] = {
        **ensure_machine_client(user, state.get("oauth_machine_client")),
        "scopes": READ_SCOPES,
    }
    save_state(state)
    state["oauth_admin_machine_client"] = {
        **ensure_machine_client(
            admin, state.get("oauth_admin_machine_client"), ADMIN_MACHINE_CLIENT_NAME
        ),
        "scopes": READ_SCOPES,
    }
    save_state(state)
    log(f"wrote {len(state)} keys to .state.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
