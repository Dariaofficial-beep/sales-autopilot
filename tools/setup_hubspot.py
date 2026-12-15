#!/usr/bin/env python3
"""Create the SDR Autopilot contact properties in HubSpot.

1. In HubSpot: Settings > Integrations > Private Apps > Create.
   Scopes: crm.schemas.contacts.read, crm.schemas.contacts.write,
           crm.schemas.deals.read, crm.schemas.deals.write
2. Run:  HUBSPOT_TOKEN=pat-xxx python tools/setup_hubspot.py
         (add --dry-run to only print what would be created,
          --lang uk for Ukrainian field names; re-running with --lang also relabels existing fields)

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


def localize(spec: dict, lang: str) -> None:
    path = ROOT / "hubspot" / f"labels.{lang}.json"
    if not path.exists():
        sys.exit(f"No labels for '{lang}': {path.relative_to(ROOT)} is missing.")
    tr = json.loads(path.read_text(encoding="utf-8"))
    for key in ("group", "deal_group"):
        spec[key]["label"] = tr["groups"].get(spec[key]["name"], spec[key]["label"])
    for p in spec["contact_properties"] + spec["deal_properties"]:
        p["label"] = tr["properties"].get(p["name"], p["label"])
        for o in p.get("options", []):
            o["label"] = tr["options"].get(p["name"], {}).get(o["value"], o["label"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--lang", default="en", help="en (default) or uk: language of field labels in HubSpot")
    args = ap.parse_args()

    spec = json.loads((ROOT / "hubspot" / "properties.json").read_text(encoding="utf-8"))
    if args.lang != "en":
        localize(spec, args.lang)
    plan = [("contacts", spec["group"], spec["contact_properties"]),
            ("deals", spec["deal_group"], spec["deal_properties"])]

    if args.dry_run:
        for obj, group, props in plan:
            print(f"{obj}: group {group['name']}")
            for p in props:
                print(f"  {p['name']:<28} {p['type']}/{p['fieldType']:<16} {p['label']}")
        return

    token = os.environ.get("HUBSPOT_TOKEN")
    if not token:
        sys.exit("Set HUBSPOT_TOKEN (a HubSpot private app token) in the environment.")

    failed = 0
    for obj, group, props in plan:
        status, _ = call(token, "GET", f"/crm/v3/properties/{obj}/groups/{group['name']}")
        if status == 401:
            sys.exit("HubSpot rejected the token (401). Check the private app token and its scopes.")
        if status == 404:
            status, res = call(token, "POST", f"/crm/v3/properties/{obj}/groups",
                               {"name": group["name"], "label": group["label"], "displayOrder": -1})
            print(("created" if status in (200, 201) else f"FAILED {status} {res}") + f"  {obj} group {group['name']}")
        for p in props:
            status, _ = call(token, "GET", f"/crm/v3/properties/{obj}/{p['name']}")
            if status == 200:
                if args.lang != "en":
                    update = {k: p[k] for k in ("label", "options") if k in p}
                    status, res = call(token, "PATCH", f"/crm/v3/properties/{obj}/{p['name']}", update)
                    print(("relabeled" if status == 200 else f"FAILED relabel {status}") + f" {obj}.{p['name']}")
                else:
                    print(f"exists   {obj}.{p['name']}")
                continue
            body = dict(p, groupName=group["name"])
            status, res = call(token, "POST", f"/crm/v3/properties/{obj}", body)
            if status in (200, 201):
                print(f"created  {obj}.{p['name']}")
            else:
                failed += 1
                print(f"FAILED   {obj}.{p['name']}: {status} {res.get('message', res)}")
    if failed:
        sys.exit(f"{failed} properties failed. Check the token scopes and your plan's custom property limit (docs/setup.md).")
    print("Done. Add the 'SDR Autopilot' group to the contact sidebar and 'Sales Autopilot' to the deal sidebar.")


if __name__ == "__main__":
    main()
