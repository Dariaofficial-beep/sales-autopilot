#!/usr/bin/env python3
"""Create the SDR Autopilot contact properties in HubSpot.

1. In HubSpot: Settings > Integrations > Private Apps > Create.
   Scopes: crm.objects.contacts.read, crm.objects.contacts.write,
           crm.schemas.contacts.read, crm.schemas.contacts.write
2. Run:  HUBSPOT_TOKEN=pat-xxx python tools/setup_hubspot.py
         (add --dry-run to only print what would be created)

The token is read from the environment only and never written anywhere.
Existing properties are left as they are, so the script is safe to re-run.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.hubapi.com"
ROOT = Path(__file__).resolve().parent.parent


def call(token: str, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(
        API + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except json.JSONDecodeError:
            return e.code, {}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    spec = json.loads((ROOT / "hubspot" / "properties.json").read_text(encoding="utf-8"))
    group = spec["group"]
    props = spec["contact_properties"]

    if args.dry_run:
        print(f"Group: {group['name']}")
        for p in props:
            print(f"  {p['name']:<28} {p['type']}/{p['fieldType']}")
        return

    token = os.environ.get("HUBSPOT_TOKEN")
    if not token:
        sys.exit("Set HUBSPOT_TOKEN (a HubSpot private app token) in the environment.")

    status, _ = call(token, "GET", f"/crm/v3/properties/contacts/groups/{group['name']}")
    if status == 404:
        status, res = call(token, "POST", "/crm/v3/properties/contacts/groups",
                           {"name": group["name"], "label": group["label"], "displayOrder": -1})
        print(("created" if status in (200, 201) else f"FAILED {status} {res}") + f"  group {group['name']}")
    elif status == 401:
        sys.exit("HubSpot rejected the token (401). Check the private app token and its scopes.")

    failed = 0
    for p in props:
        status, _ = call(token, "GET", f"/crm/v3/properties/contacts/{p['name']}")
        if status == 200:
            print(f"exists   {p['name']}")
            continue
        body = {k: v for k, v in p.items()}
        body["groupName"] = group["name"]
        status, res = call(token, "POST", "/crm/v3/properties/contacts", body)
        if status in (200, 201):
            print(f"created  {p['name']}")
        else:
            failed += 1
            print(f"FAILED   {p['name']}: {status} {res.get('message', res)}")
    if failed:
        sys.exit(f"{failed} properties failed. Check the token scopes and your plan's custom property limit (docs/setup.md).")
    print("Done. Add the 'SDR Autopilot' group to your contact record sidebar to review drafts comfortably.")


if __name__ == "__main__":
    main()
