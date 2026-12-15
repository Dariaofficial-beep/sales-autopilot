#!/usr/bin/env python3
"""Build Make.com scenario blueprints from config/*.yaml and prompts/*.md.

Usage:
    python tools/build_blueprints.py            # your config/*.yaml -> make/blueprints-local/ (git-ignored)
    python tools/build_blueprints.py --example  # config/*.example.yaml -> make/blueprints/ (committed samples)

The output JSON files can be imported in Make: Scenarios > Create > ... > Import Blueprint.
No credentials are written into blueprints: you pick your own connections after import.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("PyYAML is required: pip install pyyaml")

ROOT = Path(__file__).resolve().parent.parent

HUBSPOT_PROPS = [
    "firstname", "lastname", "email", "phone", "company", "jobtitle", "website",
    "sdr_status", "sdr_apollo_id", "sdr_linkedin_url", "sdr_ai_score", "sdr_ai_summary",
    "sdr_ai_pain", "sdr_ai_offer", "sdr_draft_email_subject", "sdr_draft_email_body",
    "sdr_draft_sms", "sdr_sms_consent", "sdr_step",
]

# Make formula that returns today's date (UTC midnight) as epoch milliseconds, for HubSpot date filters.
TODAY_MS = "{{formatDate(parseDate(formatDate(now; YYYY-MM-DD; UTC); YYYY-MM-DD; UTC); x)}}"
TODAY_ISO = "{{formatDate(now; YYYY-MM-DD; UTC)}}"
# Claude's text output, with accidental ```json fences stripped.
def claude_text(mod_id: int) -> str:
    return (
        "{{trim(replace(replace(get(map(%d.content; text; type; text); 1); ```json; emptystring); ```; emptystring))}}"
        % mod_id
    )


# ---------------------------------------------------------------- helpers

def load_yaml(name: str, example: bool) -> dict:
    path = ROOT / "config" / (f"{name}.example.yaml" if example else f"{name}.yaml")
    if not path.exists():
        sys.exit(f"Missing {path.relative_to(ROOT)}. Copy {name}.example.yaml to {name}.yaml and edit it.")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def find_placeholders(obj, path="") -> list[str]:
    hits = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            hits += find_placeholders(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            hits += find_placeholders(v, f"{path}[{i}]")
    elif isinstance(obj, str) and obj.strip().upper().startswith("REPLACE"):
        hits.append(path.lstrip("."))
    return hits


def render_offers(offers: list[dict]) -> str:
    lines = []
    for i, o in enumerate(offers, 1):
        lines.append(f"{i}. {o['name']}")
        for key in ("for", "problem", "outcome", "proof"):
            if o.get(key):
                lines.append(f"   - {key}: {o[key]}")
    return "\n".join(lines)


def fill_prompt(name: str, build_vars: dict, make_vars: dict) -> str:
    text = (ROOT / "prompts" / name).read_text(encoding="utf-8")
    for k, v in build_vars.items():
        text = text.replace(f"[[{k}]]", str(v))
    for k, v in make_vars.items():
        text = text.replace(f"<<{k}>>", v)
    leftovers = [t for t in ("[[", "<<") if t in text]
    if leftovers:
        sys.exit(f"Unfilled placeholder in prompts/{name}")
    return text


def pos(i: int, row: int = 0) -> dict:
    return {"designer": {"x": 300 * i, "y": 150 * row}}


def hubspot_call(mid: int, method: str, url: str, body: str | None = None, **extra) -> dict:
    mapper = {"url": url, "method": method, "headers": [{"key": "Content-Type", "value": "application/json"}], "qs": []}
    if body is not None:
        mapper["body"] = body
    return {"id": mid, "module": "hubspotcrm:MakeAPICall", "version": 2, "parameters": {},
            "mapper": mapper, "metadata": pos(mid), **extra}


def hubspot_search(mid: int, filters: list[dict], limit: int, props=HUBSPOT_PROPS, **extra) -> dict:
    body = json.dumps({"filterGroups": [{"filters": filters}], "properties": props, "limit": limit},
                      ensure_ascii=False, indent=2)
    return hubspot_call(mid, "POST", "/crm/v3/objects/contacts/search", body, **extra)


def apollo_call(mid: int, url: str, body: str, **extra) -> dict:
    return {"id": mid, "module": "apollo:makeApiCall", "version": 1, "parameters": {},
            "mapper": {"url": url, "method": "POST",
                       "headers": [{"key": "Content-Type", "value": "application/json"}],
                       "qs": [], "body": body},
            "metadata": pos(mid), **extra}


def claude(mid: int, prompt: str, cfg: dict) -> dict:
    return {"id": mid, "module": "anthropic-claude:createAMessage", "version": 1, "parameters": {},
            "mapper": {"model": cfg["claude"]["model"], "max_tokens": cfg["claude"]["max_tokens"],
                       "messages": [{"role": "user", "inputType": "single", "content": prompt}]},
            "metadata": pos(mid)}


def iterator(mid: int, array: str) -> dict:
    return {"id": mid, "module": "builtin:BasicFeeder", "version": 1, "parameters": {},
            "mapper": {"array": array}, "metadata": pos(mid)}


def set_var(mid: int, name: str, value: str) -> dict:
    return {"id": mid, "module": "util:SetVariable2", "version": 1, "parameters": {},
            "mapper": {"name": name, "value": value}, "metadata": pos(mid)}


def parse_json(mid: int, text: str) -> dict:
    return {"id": mid, "module": "json:ParseJSON", "version": 1, "parameters": {},
            "mapper": {"json": text}, "metadata": pos(mid)}


def to_json(mid: int, value: str) -> dict:
    return {"id": mid, "module": "json:TransformToJSON", "version": 1, "parameters": {},
            "mapper": {"object": value}, "metadata": pos(mid)}


def telegram(mid: int, cfg: dict, text: str, **extra) -> dict:
    return {"id": mid, "module": "telegram:SendReplyMessage", "version": 1, "parameters": {},
            "mapper": {"chatId": str(cfg["telegram"]["chat_id"]), "text": text,
                       "disableWebPagePreview": True},
            "metadata": pos(mid), **extra}


def flt(name: str, *conds: tuple[str, str, str | None]) -> dict:
    row = []
    for a, o, b in conds:
        c = {"a": a, "o": o}
        if b is not None:
            c["b"] = b
        row.append(c)
    return {"name": name, "conditions": [row]}


def blueprint(name: str, flow: list[dict]) -> dict:
    return {
        "name": name,
        "flow": flow,
        "metadata": {
            "version": 1,
            "scenario": {"roundtrips": 1, "maxErrors": 3, "autoCommit": True, "autoCommitTriggerLast": True,
                         "sequential": True, "confidential": False, "dataloss": False, "dlq": False,
                         "freshVariables": False},
            "designer": {"orphans": []},
        },
    }


def record_link(cfg: dict, contact_id: str) -> str:
    return f"https://app.hubspot.com/contacts/{cfg['hubspot']['portal_id']}/record/0-1/{contact_id}"


# ---------------------------------------------------------------- scenarios

def s0_manual_intake(cfg: dict) -> dict:
    body = """{
  "properties": {
    "firstname": "{{1.first_name}}",
    "lastname": "{{1.last_name}}",
    "email": "{{1.email}}",
    "phone": "{{1.phone}}",
    "company": "{{1.company}}",
    "website": "{{1.website}}",
    "jobtitle": "{{1.title}}",
    "sdr_linkedin_url": "{{1.linkedin_url}}",
    "sdr_sms_consent": "{{ifempty(1.sms_consent; false)}}",
    "sdr_lead_source": "{{ifempty(1.source; manual)}}",
    "sdr_status": "new"
  }
}"""
    return blueprint("SDR 0 - Manual lead intake (webhook)", [
        {"id": 1, "module": "gateway:CustomWebHook", "version": 1, "parameters": {"maxResults": 1},
         "mapper": {}, "metadata": pos(0)},
        hubspot_call(2, "POST", "/crm/v3/objects/contacts", body,
                     onerror=[{"id": 4, "module": "builtin:Ignore", "version": 1, "parameters": {},
                               "mapper": {}, "metadata": pos(2, 1)}]),
        {"id": 3, "module": "gateway:WebhookRespond", "version": 1, "parameters": {},
         "mapper": {"status": 200, "body": "{\"ok\": true, \"contact_id\": \"{{2.body.id}}\"}",
                    "headers": [{"key": "Content-Type", "value": "application/json"}]},
         "metadata": pos(3)},
    ])


def s1_sourcing(cfg: dict, icp: dict) -> dict:
    search = dict(icp.get("apollo_search", {}))
    search["per_page"] = cfg["limits"]["new_leads_per_day"]
    body = json.dumps(search, ensure_ascii=False, indent=2)
    # random page so each day returns different people; duplicates are skipped anyway
    body = body[:-2] + ',\n  "page": {{floor(random * ' + str(cfg["limits"].get("search_pages", 20)) + ') + 1}}\n}'
    create = """{
  "properties": {
    "firstname": "{{2.first_name}}",
    "jobtitle": "{{2.title}}",
    "company": "{{2.organization.name}}",
    "sdr_apollo_id": "{{2.id}}",
    "sdr_lead_source": "apollo",
    "sdr_status": "new"
  }
}"""
    return blueprint("SDR 1 - Find leads in Apollo", [
        apollo_call(1, "/api/v1/mixed_people/api_search", body),
        iterator(2, "{{1.body.people}}"),
        hubspot_search(3, [{"propertyName": "sdr_apollo_id", "operator": "EQ", "value": "{{2.id}}"}], 1,
                       props=["sdr_apollo_id"]),
        hubspot_call(4, "POST", "/crm/v3/objects/contacts", create,
                     filter=flt("Not in HubSpot yet", ("{{3.body.total}}", "number:equal", "0"))),
    ])


def s2_enrich(cfg: dict, icp: dict, offers: dict) -> dict:
    lim = cfg["limits"]
    prompt = fill_prompt("01-dossier-and-drafts.md", {
        "SENDER_NAME": cfg["sender"]["name"], "SENDER_COMPANY": cfg["sender"]["company"],
        "LANGUAGE": cfg["sender"]["language"], "OFFERS": render_offers(offers["offers"]),
        "ICP_SUMMARY": str(icp.get("summary", "")).strip(), "EMAIL_MAX_WORDS": lim["email_max_words"],
        "SMS_OPTOUT": cfg["sender"]["sms_optout"], "MIN_SCORE": lim["min_score"],
    }, {
        "APOLLO_JSON": "{{5.json}}",
        "WEBSITE_TEXT": "{{substring(stripHTML(ifempty(4.data; emptystring)); 0; 6000)}}",
    })
    match = """{
  "id": "{{2.properties.sdr_apollo_id}}",
  "linkedin_url": "{{2.properties.sdr_linkedin_url}}",
  "email": "{{2.properties.email}}",
  "first_name": "{{2.properties.firstname}}",
  "last_name": "{{2.properties.lastname}}",
  "organization_name": "{{2.properties.company}}",
  "domain": "{{2.properties.website}}",
  "reveal_personal_emails": false
}"""
    verified = "{{if(3.body.person.email_status = verified; 3.body.person.email; emptystring)}}"
    status = ("{{if(" + verified[2:-2] + "; if(8.sdr_ai_score >= " + str(lim["min_score"]) +
              "; draft_ready; disqualified); no_email)}}")
    update = """{
  "properties": {
    "email": "%s",
    "lastname": "{{ifempty(2.properties.lastname; 3.body.person.last_name)}}",
    "jobtitle": "{{ifempty(3.body.person.title; 2.properties.jobtitle)}}",
    "website": "{{ifempty(2.properties.website; 3.body.person.organization.website_url)}}",
    "sdr_linkedin_url": "{{ifempty(2.properties.sdr_linkedin_url; 3.body.person.linkedin_url)}}",
    "sdr_status": "%s"
  }
}""" % (verified, status)
    err_patch = '{"properties": {"sdr_status": "error"}}'
    text = ("Draft ready to review: {{2.properties.firstname}} {{3.body.person.last_name}}, "
            "{{3.body.person.title}} at {{3.body.person.organization.name}}\n"
            "Score: {{8.sdr_ai_score}}/10\nOffer: {{8.sdr_ai_offer}}\nSubject: {{8.sdr_draft_email_subject}}\n"
            + record_link(cfg, "{{2.id}}"))
    return blueprint("SDR 2 - Enrich, AI dossier and drafts", [
        hubspot_search(1, [{"propertyName": "sdr_status", "operator": "EQ", "value": "new"}], lim["enrich_per_run"]),
        iterator(2, "{{1.body.results}}"),
        apollo_call(3, "/api/v1/people/match", match, onerror=[
            hubspot_call(20, "PATCH", "/crm/v3/objects/contacts/{{2.id}}", err_patch),
            {"id": 21, "module": "builtin:Ignore", "version": 1, "parameters": {}, "mapper": {},
             "metadata": pos(21, 1)},
        ]),
        {"id": 4, "module": "http:MakeRequest", "version": 4, "parameters": {"authenticationType": "noAuth"},
         "mapper": {"url": "{{3.body.person.organization.website_url}}", "method": "get",
                    "headers": [], "queryParameters": [], "contentType": "", "parseResponse": False},
         "metadata": pos(4),
         "onerror": [{"id": 22, "module": "builtin:Resume", "version": 1, "parameters": {},
                      "mapper": {}, "metadata": pos(22, 1)}]},
        to_json(5, "{{3.body.person}}"),
        claude(6, prompt, cfg),
        set_var(7, "dossier", claude_text(6)),
        parse_json(8, "{{7.dossier}}"),
        hubspot_call(9, "PATCH", "/crm/v3/objects/contacts/{{2.id}}", '{"properties": {{7.dossier}}}'),
        hubspot_call(10, "PATCH", "/crm/v3/objects/contacts/{{2.id}}", update),
        telegram(11, cfg, text, filter=flt(
            "Worth contacting",
            ("{{8.sdr_ai_score}}", "number:greaterorequal", str(lim["min_score"])),
            (verified, "exist", None),
        )),
    ])


def s3_send(cfg: dict) -> dict:
    lim = cfg["limits"]
    dmin, dmax = lim["delay_min_seconds"], lim["delay_max_seconds"]
    d1, d2 = (lim["followup_days"] + [4, 4])[:2]
    step_next = "parseNumber(ifempty(3.properties.sdr_step; 0)) + 1"
    next_date = ("{{if(" + step_next + " < " + str(lim["max_steps"]) + "; formatDate(addDays(now; if(" + step_next +
                 " = 1; " + str(d1) + "; " + str(d2) + ")); YYYY-MM-DD; UTC); emptystring)}}")
    footer = cfg["sender"]["email_footer"].replace("<", "&lt;").replace(">", "&gt;")
    log_email = """{
  "properties": {
    "hs_timestamp": "{{formatDate(now; YYYY-MM-DDTHH:mm:ss.SSS; UTC)}}Z",
    "hs_email_direction": "EMAIL",
    "hs_email_status": "SENT",
    "hs_email_subject": {{5.json}},
    "hs_email_text": {{6.json}}
  },
  "associations": [
    {"to": {"id": "{{3.id}}"}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 198}]}
  ]
}"""
    mark_sent = """{
  "properties": {
    "sdr_status": "sent",
    "sdr_step": "{{%s}}",
    "sdr_last_sent_date": "%s",
    "sdr_next_followup_date": "%s"
  }
}""" % (step_next, TODAY_ISO, next_date)
    sms = cfg.get("sms", {})
    flow = [
        hubspot_search(1, [{"propertyName": "sdr_last_sent_date", "operator": "EQ", "value": TODAY_MS}], 1,
                       props=["sdr_last_sent_date"]),
        hubspot_search(2, [{"propertyName": "sdr_status", "operator": "EQ", "value": "approved"}],
                       lim["emails_per_run"],
                       filter=flt("Under the daily cap", ("{{1.body.total}}", "number:less", str(lim["emails_per_day"])))),
        iterator(3, "{{2.body.results}}"),
        {"id": 4, "module": "util:FunctionSleep", "version": 1, "parameters": {},
         "mapper": {"duration": "{{floor(random * %d) + %d}}" % (max(dmax - dmin, 1), dmin)}, "metadata": pos(4)},
        to_json(5, "{{3.properties.sdr_draft_email_subject}}"),
        to_json(6, "{{3.properties.sdr_draft_email_body}}"),
        {"id": 7, "module": "google-email:ActionSendEmail", "version": 2, "parameters": {},
         "mapper": {"to": ["{{3.properties.email}}"], "subject": "{{3.properties.sdr_draft_email_subject}}",
                    "html": "{{replace(3.properties.sdr_draft_email_body; /\\n/g; <br>)}}<br><br>" + footer},
         "metadata": pos(7),
         "filter": flt("Has email and draft",
                       ("{{3.properties.email}}", "exist", None),
                       ("{{3.properties.sdr_draft_email_body}}", "exist", None))},
        hubspot_call(8, "POST", "/crm/v3/objects/emails", log_email),
        hubspot_call(9, "PATCH", "/crm/v3/objects/contacts/{{3.id}}", mark_sent),
    ]
    if sms.get("enabled"):
        flow.append({
            "id": 10, "module": "twilio:SendSMS", "version": 2, "parameters": {},
            "mapper": {"fromType": "phone", "from": str(sms.get("from_number", "")), "to": "{{3.properties.phone}}",
                       "messageBody": "body", "body": "{{3.properties.sdr_draft_sms}}"},
            "metadata": pos(10),
            "filter": flt("Consent given, first touch only",
                          ("{{3.properties.sdr_sms_consent}}", "text:equal", "true"),
                          ("{{3.properties.phone}}", "exist", None),
                          ("{{3.properties.sdr_draft_sms}}", "exist", None),
                          ("{{ifempty(3.properties.sdr_step; 0)}}", "number:equal", "0")),
        })
    return blueprint("SDR 3 - Send approved messages", flow)


def s4_followups(cfg: dict) -> dict:
    lim = cfg["limits"]
    prompt = fill_prompt("02-follow-up.md", {
        "SENDER_NAME": cfg["sender"]["name"], "SENDER_COMPANY": cfg["sender"]["company"],
        "LANGUAGE": cfg["sender"]["language"], "FOLLOWUP_MAX_WORDS": lim["followup_max_words"],
    }, {
        "STEP": "{{2.properties.sdr_step}}", "PREV_SUBJECT": "{{2.properties.sdr_draft_email_subject}}",
        "PREV_BODY": "{{2.properties.sdr_draft_email_body}}", "SUMMARY": "{{2.properties.sdr_ai_summary}}",
        "PAIN": "{{2.properties.sdr_ai_pain}}", "OFFER": "{{2.properties.sdr_ai_offer}}",
    })
    filters = [
        {"propertyName": "sdr_status", "operator": "EQ", "value": "sent"},
        {"propertyName": "sdr_next_followup_date", "operator": "LTE", "value": TODAY_MS},
        {"propertyName": "sdr_step", "operator": "LT", "value": str(lim["max_steps"])},
    ]
    text = ("Follow-up draft ready: {{2.properties.firstname}} {{2.properties.lastname}} "
            "({{2.properties.company}}), step {{2.properties.sdr_step}}\n" + record_link(cfg, "{{2.id}}"))
    return blueprint("SDR 4 - Draft follow-ups", [
        hubspot_search(1, filters, 50),
        iterator(2, "{{1.body.results}}"),
        claude(3, prompt, cfg),
        set_var(4, "followup", claude_text(3)),
        parse_json(5, "{{4.followup}}"),
        hubspot_call(6, "PATCH", "/crm/v3/objects/contacts/{{2.id}}", '{"properties": {{4.followup}}}'),
        hubspot_call(7, "PATCH", "/crm/v3/objects/contacts/{{2.id}}",
                     '{"properties": {"sdr_status": "draft_ready"}}'),
        telegram(8, cfg, text),
    ])


def s5_replies(cfg: dict) -> dict:
    prompt = fill_prompt("03-reply-classifier.md", {"LANGUAGE": cfg["sender"]["language"]}, {
        "FROM": "{{1.from.name}} <{{1.from.address}}>", "SUBJECT": "{{1.subject}}",
        "BODY": "{{substring(ifempty(1.text; stripHTML(1.html)); 0; 4000)}}",
    })
    cid = "{{get(get(2.body.results; 1); id)}}"
    status = ("{{switch(5.category; interested; replied; not_now; nurture; not_interested; not_interested; "
              "unsubscribe; do_not_contact; replied)}}")
    patch = """{
  "properties": {
    "sdr_status": "%s",
    "sdr_next_followup_date": "",
    "sdr_last_reply_summary": {{6.json}}
  }
}""" % status
    deal = json.dumps({
        "properties": {"dealname": "SDR: {{1.from.address}}", "pipeline": cfg["hubspot"]["deal_pipeline_id"],
                       "dealstage": cfg["hubspot"]["deal_stage_id"]},
        "associations": [{"to": {"id": cid},
                          "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 3}]}],
    }, ensure_ascii=False, indent=2)
    text = ("New reply ({{5.category}}) from {{1.from.name}} <{{1.from.address}}>\n{{5.summary}}\n"
            + record_link(cfg, cid))
    return blueprint("SDR 5 - Classify replies", [
        {"id": 1, "module": "google-email:TriggerNewEmail", "version": 2,
         "parameters": {"folder": "INBOX", "searchType": "gmail",
                        "xGmRaw": "in:inbox -from:me -category:promotions -category:social newer_than:2d",
                        "markSeen": False, "maxResults": 20},
         "mapper": {}, "metadata": pos(1)},
        hubspot_search(2, [
            {"propertyName": "email", "operator": "EQ", "value": "{{1.from.address}}"},
            {"propertyName": "sdr_status", "operator": "IN", "values": ["sent", "draft_ready", "approved"]},
        ], 1, props=["email", "sdr_status"]),
        claude(3, prompt, cfg) | {"filter": flt("Sender is an active lead", ("{{2.body.total}}", "number:greater", "0"))},
        set_var(4, "reply", claude_text(3)),
        parse_json(5, "{{4.reply}}"),
        to_json(6, "{{5.summary}}"),
        hubspot_call(7, "PATCH", "/crm/v3/objects/contacts/" + cid, patch,
                     filter=flt("Not an auto-reply", ("{{5.category}}", "text:notequal", "out_of_office"))),
        telegram(8, cfg, text),
        hubspot_call(9, "POST", "/crm/v3/objects/deals", deal,
                     filter=flt("Interested", ("{{5.category}}", "text:equal", "interested"))),
    ])


SCHEDULES = {
    "00-manual-lead-intake.json": {"type": "immediately"},
    "01-find-leads-apollo.json": {"type": "daily", "time": "sourcing_time"},
    "02-enrich-dossier-drafts.json": {"type": "indefinitely", "interval": 900},
    "03-send-approved.json": {"type": "indefinitely", "interval": 900, "window": True},
    "04-draft-followups.json": {"type": "daily", "time": "followups_time"},
    "05-classify-replies.json": {"type": "indefinitely", "interval": 900},
}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--example", action="store_true", help="build from *.example.yaml (placeholders allowed)")
    ap.add_argument("--out", help="output folder (default: make/blueprints for --example, "
                                   "else make/blueprints-local, which is git-ignored)")
    args = ap.parse_args()

    cfg = load_yaml("settings", args.example)
    icp = load_yaml("icp", args.example)
    offers = load_yaml("offers", args.example)
    if not args.example:
        bad = find_placeholders(offers) + find_placeholders(cfg)
        if bad:
            sys.exit("Fill in these REPLACE placeholders first: " + ", ".join(bad))

    out = Path(args.out) if args.out else ROOT / "make" / ("blueprints" if args.example else "blueprints-local")
    out.mkdir(parents=True, exist_ok=True)
    built = {
        "00-manual-lead-intake.json": s0_manual_intake(cfg),
        "01-find-leads-apollo.json": s1_sourcing(cfg, icp),
        "02-enrich-dossier-drafts.json": s2_enrich(cfg, icp, offers),
        "03-send-approved.json": s3_send(cfg),
        "04-draft-followups.json": s4_followups(cfg),
        "05-classify-replies.json": s5_replies(cfg),
    }
    for fname, bp in built.items():
        (out / fname).write_text(json.dumps(bp, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    sch = cfg.get("schedule", {})
    schedules = {}
    for fname, s in SCHEDULES.items():
        entry = {"type": s["type"]}
        if "interval" in s:
            entry["interval"] = s["interval"]
        if "time" in s:
            entry["time"] = sch.get(s["time"], "09:00")
        if s.get("window"):
            entry["restrict"] = [{"days": sch.get("send_days", [1, 2, 3, 4, 5]),
                                  "time": [sch.get("send_window_start", "09:00"), sch.get("send_window_end", "18:00")]}]
        schedules[fname] = entry
    (out / "schedules.json").write_text(json.dumps(schedules, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(built)} blueprints + schedules.json to {out}")


if __name__ == "__main__":
    main()
