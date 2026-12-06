"""Re-price the live Dawnlist Mac App Store subscription for 2.0.

    .venv/Scripts/python tools/asc_subscription_reprice.py            # plan only, changes nothing
    .venv/Scripts/python tools/asc_subscription_reprice.py --apply    # Spencer's approval first

WHY A SEPARATE SCRIPT. `asc_subscription_price.py` creates the FIRST price and
deliberately refuses when a price row already exists, so it cannot re-price.
2.0 dropped the bought job feed, and with it most of the running cost, so the
price came down from $79 to $9.99 (US) / £9.99 (UK) — Spencer's decision of
2026-12-04.

WHAT --apply DOES. One `subscriptionPrices` POST per territory, starting
two days from today (Apple answers 409 for any start date sooner than that): USA at the $9.99 point, GBR at the £9.99 point, and every other
territory at Apple's own EQUALISATION of the $9.99 point (what Apple would
pick to match it in that currency). Equalisation is read from
`subscriptionPricePoints/{id}/equalizations`, never computed here.

A DECREASE REACHES EXISTING SUBSCRIBERS. Apple applies a lower price to
current subscribers at their next renewal without asking them;
`preserveCurrentPrice` only matters for increases, and it is sent as False so
nobody is left paying $79 for the same product.

Without --apply this only reads.
"""
from __future__ import annotations

import pathlib
import sys
from datetime import date, timedelta

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from tools.asc import call, errs  # noqa: E402

SUBSCRIPTION = "6809984690"
TARGETS = {"USA": 9.99, "GBR": 9.99}
#: Apple refuses a price change that starts sooner than this.
LEAD_DAYS = 2


def _paged(url: str, limit_pages: int = 20) -> list[dict]:
    out, pages = [], 0
    while url and pages < limit_pages:
        st, d = call("GET", url)
        if st != 200:
            sys.exit(f"{url.split('?')[0]} -> {st}: {errs(d)}")
        out += d.get("data", [])
        nxt = (d.get("links") or {}).get("next")
        url = nxt.split("/v1/", 1)[1] if nxt and "/v1/" in nxt else None
        pages += 1
    return out


def point_for(territory: str, price: float) -> dict:
    points = _paged(f"subscriptions/{SUBSCRIPTION}/pricePoints"
                    f"?filter[territory]={territory}&limit=200")
    for p in points:
        a = p["attributes"]
        if a.get("customerPrice") and abs(float(a["customerPrice"]) - price) < 0.005:
            return p
    sys.exit(f"no {price:.2f} point for {territory} in {len(points)} points")


def equalisations(point_id: str) -> list[dict]:
    return _paged(f"subscriptionPricePoints/{point_id}/equalizations"
                  f"?limit=200&include=territory")


def territory_of(point: dict) -> str:
    rel = point.get("relationships", {}).get("territory", {}).get("data") or {}
    return rel.get("id", "?")


def post_price(point_id: str, start: str) -> tuple[int, str]:
    st, d = call("POST", "subscriptionPrices", {
        "data": {"type": "subscriptionPrices",
                 "attributes": {"preserveCurrentPrice": False,
                                "startDate": start},
                 "relationships": {
                     "subscription": {"data": {"type": "subscriptions",
                                               "id": SUBSCRIPTION}},
                     "subscriptionPricePoint": {
                         "data": {"type": "subscriptionPricePoints",
                                  "id": point_id}}}}})
    return st, ("" if st in (200, 201) else errs(d))


def main() -> int:
    apply = "--apply" in sys.argv
    current = _paged(f"subscriptions/{SUBSCRIPTION}/prices?limit=200"
                     f"&include=subscriptionPricePoint")
    print(f"current price rows   {len(current)}")

    usa = point_for("USA", TARGETS["USA"])
    gbr = point_for("GBR", TARGETS["GBR"])
    plan = {"USA": usa, "GBR": gbr}
    for p in equalisations(usa["id"]):
        terr = territory_of(p)
        if terr not in plan:
            plan[terr] = p
    print(f"planned territories  {len(plan)}")
    for terr in ("USA", "GBR", "CAN", "AUS", "DEU", "FRA", "JPN", "IND"):
        if terr in plan:
            a = plan[terr]["attributes"]
            print(f"  {terr}  price {a.get('customerPrice')}  "
                  f"proceeds {a.get('proceeds')}")

    if not apply:
        print("\nplan only — nothing was changed. Re-run with --apply once "
              "Spencer has approved the price.")
        return 0

    start = (date.today() + timedelta(days=LEAD_DAYS)).isoformat()
    failed = []
    for terr, p in plan.items():
        st, err = post_price(p["id"], start)
        if st not in (200, 201):
            failed.append((terr, st, err))
    print(f"posted {len(plan) - len(failed)} of {len(plan)}")
    for terr, st, err in failed:
        print(f"  FAILED {terr}: {st} {err}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
