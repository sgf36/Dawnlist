"""Exercise the SHIPPED path against the LIVE service, with the shipped identity.

    python tools/smoke_live.py DAWN-XXXX-XXXX-XXXX-XXXX

Costs nothing. It calls `/v1/licence` — the one request every shipped build
makes to the service — through the real client function and the real
transport, with the shipped User-Agent.

WHY THIS EXISTS, AND WHY A UNIT TEST WAS NOT ENOUGH
---------------------------------------------------
On 2026-09-08 the application could not reach its own service at all.
Cloudflare refused urllib's default user-agent with error 1010 — "banned based
on your browser's signature" — so every request from every shipped build would
have failed, on every machine.

Both halves of the verification were structurally incapable of seeing it:

  * every unit test INJECTS the transport, so none of them makes a real
    request and none could meet the block;
  * every manual check used `curl`, whose user-agent is not blocked — so the
    manual verification passed while the actual client could not connect.

A unit test now pins the user-agent, and that catches this exact regression.
It cannot catch the NEXT one, because the failure was never really about a
header: it was about no one ever running the shipped client against the real
service. Only a real request proves reachability.

WHAT IT DELIBERATELY DOES NOT DO
--------------------------------
It changes nothing. A licence check reads the licence row and returns it;
nothing is written, nothing is billed.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: python tools/smoke_live.py <licence-key> [base-url]",
              file=sys.stderr)
        print("\nAny active licence works. It changes nothing.",
              file=sys.stderr)
        return 2

    licence = sys.argv[1].strip()

    # Imported here, after the path is set, and by the SAME names the
    # application uses. Reaching for `requests` or a hand-rolled call would
    # test something that is not what ships, which is the whole failure this
    # script exists to prevent.
    from app.core import entitlement
    from app.core.http import USER_AGENT

    if len(sys.argv) > 2:
        entitlement.WORKER_BASE = sys.argv[2]

    print("client  : entitlement.licence_check, the function the application uses")
    print(f"identity: {USER_AGENT}")
    print(f"service : {entitlement.WORKER_BASE}")
    print()

    outcome, body = entitlement.licence_check(licence)
    if outcome == "unreachable":
        print(f"FAILED — the service could not be reached: {body or 'no body'}",
              file=sys.stderr)
        print("If the raw error mentions 1010, Cloudflare is refusing the "
              "client's user-agent: check app/core/http.py still sends one — "
              "the exact failure this script was written for. Nothing in the "
              "test suite will catch it: every test injects the transport.",
              file=sys.stderr)
        return 1
    if outcome == "refused":
        print(f"REFUSED — the service was reached and refused this licence: "
              f"{body.get('error')}", file=sys.stderr)
        print("Reachability is proven; use an active licence to check the "
              "rest.", file=sys.stderr)
        return 1

    print(f"  plan            {body.get('plan') or '(none assigned)'}")
    print(f"  status          {body.get('status')}")
    print()
    print("OK — the shipped client reached the live service and read its licence.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
