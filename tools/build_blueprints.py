#!/usr/bin/env python3
"""Build Make.com scenario blueprints from config/*.yaml and prompts/*.md.

Usage:
    python tools/build_blueprints.py            # your config/*.yaml -> make/blueprints-local/ (git-ignored)
    python tools/build_blueprints.py --example  # config/*.example.yaml -> make/blueprints/ (committed samples)

The output JSON files can be imported in Make: Scenarios > Create > ... > Import Blueprint.
No credentials are written into blueprints: you pick your own connections and data store after import.

Golden rule of the whole system: nothing leaves your mailbox unless a human set sdr_status = approved.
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

# Properties every contact search returns (enough context for the AI and for routing).
HUBSPOT_PROPS = [
    "firstname", "lastname", "email", "phone", "company", "jobtitle", "website", "lifecyclestage",
    "sdr_status", "sdr_after_send", "sdr_apollo_id", "sdr_linkedin_url", "sdr_ai_score", "sdr_ai_summary",
    "sdr_ai_pain", "sdr_ai_offer", "sdr_draft_email_subject", "sdr_draft_email_body",
    "sdr_draft_sms", "sdr_sms_consent", "sdr_step", "sdr_last_reply_summary", "sdr_call_notes",
    "sdr_call_summary", "sdr_next_steps", "sales_is_customer", "sales_touch_reason", "cs_nps",
]
DEAL_PROPS = ["dealname", "amount", "dealstage", "closedate", "pipeline", "hs_lastmodifieddate",
              "sales_proposal_status", "sales_renewal_date", "description"]
# Contacts in these states are never touched by automation again.
BLOCKED = ["do_not_contact", "gdpr_request", "erase_confirmed"]


def day_ms(offset: int = 0) -> str:
    """Make formula: UTC midnight of today + offset days, as epoch ms (HubSpot date filters)."""
    inner = "now" if offset == 0 else f"addDays(now; {offset})"
    return "{{formatDate(parseDate(formatDate(%s; YYYY-MM-DD; UTC); YYYY-MM-DD; UTC); x)}}" % inner


def day_iso(offset: int = 0, wrap: bool = True) -> str:
    inner = "now" if offset == 0 else f"addDays(now; {offset})"
    f = f"formatDate({inner}; YYYY-MM-DD; UTC)"
    return "{{" + f + "}}" if wrap else f


TODAY_MS = day_ms()
TODAY_ISO = day_iso()


def claude_text(mod_id: int) -> str:
    """Claude's text output, with accidental ```json fences stripped."""
    return (
        "{{trim(replace(replace(get(map(%d.content; text; type; text); 1); ```json; emptystring); ```; emptystring))}}"
        % mod_id
    )


def is_customer(ref: str) -> str:
    """Formula condition (no braces): the contact at module `ref` is a customer."""
    return f"{ref}.properties.sales_is_customer = yes"


# ---------------------------------------------------------------- config helpers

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


def unedited_defaults(cfg: dict) -> list[str]:
    """Example values that must not reach real prospects (legal identity is required in the EU)."""
    checks = [
        ("legal.legal_name", cfg.get("legal", {}).get("legal_name"), "Acme Automation GmbH"),
        ("legal.address", cfg.get("legal", {}).get("address"), "Example Street 1, 10115 Berlin, Germany"),
        ("legal.privacy_notice_url", cfg.get("legal", {}).get("privacy_notice_url"), "https://example.com/privacy"),
        ("hubspot.portal_id", str(cfg.get("hubspot", {}).get("portal_id")), "00000000"),
        ("telegram.chat_id", str(cfg.get("telegram", {}).get("chat_id")), "000000000"),
        ("integrations.inbound_key", str((cfg.get("integrations") or {}).get("inbound_key", "x" * 24)),
         "change-me-to-a-long-random-string"),
    ]
    bad = [name for name, value, default in checks if not value or value == default]
    integ = cfg.get("integrations") or {}
    if len(str(integ.get("inbound_key", "x" * 24))) < 20:
        bad.append("integrations.inbound_key (at least 20 characters)")
    bad += [f"integrations.outbound[{i}].url" for i, t in enumerate(integ.get("outbound") or [])
            if "REPLACE" in str(t.get("url", "REPLACE")).upper()]
    return bad


def render_knowledge(kb: dict) -> str:
    if not kb:
        return "No company knowledge provided. Do not answer factual questions beyond the offer list; say the salesperson will confirm."
    out = []
    for section, items in kb.items():
        out.append(section.replace("_", " ").upper() + ":")
        for item in items or []:
            out.append("- " + (" | ".join(f"{k}: {v}" for k, v in item.items()) if isinstance(item, dict) else str(item)))
    return "\n".join(out)


def render_offers(offers: list[dict]) -> str:
    lines = []
    for i, o in enumerate(offers, 1):
        lines.append(f"{i}. {o['name']}")
        for key in ("for", "problem", "outcome", "proof", "pricing"):
            if o.get(key):
                lines.append(f"   - {key}: {o[key]}")
    return "\n".join(lines)


def footer_html(cfg: dict) -> str:
    legal = cfg.get("legal", {})
    text = legal.get("email_footer", "").format(**{k: legal.get(k, "") for k in
                                                    ("legal_name", "address", "privacy_notice_url", "data_source")})
    text = text.strip().replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return "<br><br><span style=\"color:#888;font-size:12px\">" + text.replace("\n", "<br>") + "</span>"


def fill_prompt(name: str, build_vars: dict, make_vars: dict) -> str:
    text = (ROOT / "prompts" / name).read_text(encoding="utf-8")
    for k, v in build_vars.items():
        text = text.replace(f"[[{k}]]", str(v))
    for k, v in make_vars.items():
        text = text.replace(f"<<{k}>>", v)
    if "[[" in text or "<<" in text:
        sys.exit(f"Unfilled placeholder in prompts/{name}")
    return text


UI_LANGUAGES = {"en": "English", "uk": "Ukrainian"}


def ui(cfg: dict) -> str:
    lang = str(cfg.get("ui_language", "en"))
    if lang not in UI_LANGUAGES:
        sys.exit(f"ui_language must be one of: {', '.join(UI_LANGUAGES)}")
    return lang


def M(cfg: dict, en: str, uk: str) -> str:
    """Pick the salesperson-facing text (Telegram) in the configured ui_language."""
    return uk if ui(cfg) == "uk" else en


KNOWLEDGE: dict = {}


def base_vars(cfg: dict, offers: dict | None = None) -> dict:
    v = {"SENDER_NAME": cfg["sender"]["name"], "SENDER_COMPANY": cfg["sender"]["company"],
         "LANGUAGE": cfg["sender"]["language"], "BOOKING_URL": cfg["sender"].get("booking_url", ""),
         "UI_LANGUAGE": UI_LANGUAGES[ui(cfg)], "KNOWLEDGE": render_knowledge(KNOWLEDGE)}
    if offers is not None:
        v["OFFERS"] = render_offers(offers["offers"])
    return v


# ---------------------------------------------------------------- module helpers

def pos(i: int, row: int = 0) -> dict:
    return {"designer": {"x": 300 * i, "y": 150 * row}}


def hubspot_call(mid: int, method: str, url: str, body: str | None = None, **extra) -> dict:
    mapper = {"url": url, "method": method, "headers": [{"key": "Content-Type", "value": "application/json"}], "qs": []}
    if body is not None:
        mapper["body"] = body
    return {"id": mid, "module": "hubspotcrm:MakeAPICall", "version": 2, "parameters": {},
            "mapper": mapper, "metadata": pos(mid), **extra}


def hubspot_search(mid: int, filters: list[dict] | None, limit: int, props=HUBSPOT_PROPS, obj: str = "contacts",
                   groups: list[list[dict]] | None = None, query: str | None = None, sort: str | None = None,
                   direction: str = "DESCENDING", **extra) -> dict:
    groups = groups if groups is not None else ([filters] if filters else [])
    payload: dict = {}
    if query is not None:
        payload["query"] = query
    if groups:
        payload["filterGroups"] = [{"filters": g} for g in groups]
    if sort:
        payload["sorts"] = [{"propertyName": sort, "direction": direction}]
    payload["properties"] = props
    payload["limit"] = limit
    return hubspot_call(mid, "POST", f"/crm/v3/objects/{obj}/search",
                        json.dumps(payload, ensure_ascii=False, indent=2), **extra)


def patch_contact(mid: int, cid: str, props_json: str, **extra) -> dict:
    return hubspot_call(mid, "PATCH", f"/crm/v3/objects/contacts/{cid}", '{"properties": ' + props_json + "}", **extra)


def get_contact(mid: int, cid: str, **extra) -> dict:
    return hubspot_call(mid, "GET", f"/crm/v3/objects/contacts/{cid}?properties=" + ",".join(HUBSPOT_PROPS), **extra)


def apollo_call(mid: int, url: str, body: str, **extra) -> dict:
    return {"id": mid, "module": "apollo:makeApiCall", "version": 1, "parameters": {},
            "mapper": {"url": url, "method": "POST",
                       "headers": [{"key": "Content-Type", "value": "application/json"}],
                       "qs": [], "body": body},
            "metadata": pos(mid), **extra}


def claude(mid: int, prompt: str, cfg: dict, **extra) -> dict:
    return {"id": mid, "module": "anthropic-claude:createAMessage", "version": 1, "parameters": {},
            "mapper": {"model": cfg["claude"]["model"], "max_tokens": cfg["claude"]["max_tokens"],
                       "messages": [{"role": "user", "inputType": "single", "content": prompt}]},
            "metadata": pos(mid), **extra}


def iterator(mid: int, array: str, **extra) -> dict:
    return {"id": mid, "module": "builtin:BasicFeeder", "version": 1, "parameters": {},
            "mapper": {"array": array}, "metadata": pos(mid), **extra}


def set_var(mid: int, name: str, value: str) -> dict:
    return {"id": mid, "module": "util:SetVariable2", "version": 1, "parameters": {},
            "mapper": {"name": name, "value": value}, "metadata": pos(mid)}


def parse_json(mid: int, text: str) -> dict:
    return {"id": mid, "module": "json:ParseJSON", "version": 1, "parameters": {},
            "mapper": {"json": text}, "metadata": pos(mid)}


def to_json(mid: int, value: str, **extra) -> dict:
    """TransformToJSON: {{mid.json}} is a correctly escaped JSON value (strings come quoted)."""
    return {"id": mid, "module": "json:TransformToJSON", "version": 1, "parameters": {},
            "mapper": {"object": value}, "metadata": pos(mid), **extra}


def text_agg(mid: int, feeder: int, value: str) -> dict:
    return {"id": mid, "module": "util:TextAggregator", "version": 1,
            "parameters": {"feeder": feeder, "rowSeparator": "\n"},
            "mapper": {"value": value}, "metadata": pos(mid)}


def telegram(mid: int, cfg: dict, text: str, chat: str | None = None, buttons: str | None = None,
             **extra) -> dict:
    """Telegram message. buttons=<contact id mapping> adds one-tap Approve / Reject / Rewrite / HubSpot buttons."""
    mapper = {"chatId": chat or str(cfg["telegram"]["chat_id"]), "text": text, "disableWebPagePreview": True}
    if buttons:
        mapper["replyMarkupAssembleType"] = "reply_markup_enter"
        mapper["replyMarkup"] = json.dumps({"inline_keyboard": [
            [{"text": M(cfg, "✅ Approve", "✅ Погодити"), "callback_data": f"approve:{buttons}"},
             {"text": M(cfg, "❌ Reject", "❌ Відхилити"), "callback_data": f"reject:{buttons}"}],
            [{"text": M(cfg, "✍️ Rewrite", "✍️ Переписати"), "callback_data": f"redo:{buttons}"},
             {"text": "HubSpot", "url": record_link(cfg, buttons)}],
        ]}, ensure_ascii=False)
    return {"id": mid, "module": "telegram:SendReplyMessage", "version": 1, "parameters": {},
            "mapper": mapper, "metadata": pos(mid), **extra}


def router(mid: int, *routes: list[dict]) -> dict:
    return {"id": mid, "module": "builtin:BasicRouter", "version": 1, "mapper": None,
            "metadata": pos(mid), "routes": [{"flow": r} for r in routes]}


def ignore(mid: int) -> dict:
    return {"id": mid, "module": "builtin:Ignore", "version": 1, "parameters": {}, "mapper": {},
            "metadata": pos(mid, 1)}


def suppression_check(mid: int, key_source: str, **extra) -> dict:
    """Is this person on the suppression list (erased or opted out)? Output: {{mid.exist}}."""
    return {"id": mid, "module": "datastore:ExistRecord", "version": 1, "parameters": {},
            "mapper": {"key": "{{sha256(lower(trim(ifempty(%s; none))))}}" % key_source},
            "metadata": pos(mid), **extra}


def suppression_add(mid: int, key_source: str, reason: str) -> dict:
    return {"id": mid, "module": "datastore:AddRecord", "version": 1, "parameters": {},
            "mapper": {"key": "{{sha256(lower(trim(%s)))}}" % key_source, "overwrite": True,
                       "data": {"reason": reason, "date": TODAY_ISO}},
            "metadata": pos(mid)}


def flt(name: str, *conds: tuple[str, str, str | None]) -> dict:
    row = []
    for a, o, b in conds:
        c = {"a": a, "o": o}
        if b is not None:
            c["b"] = b
        row.append(c)
    return {"name": name, "conditions": [row]}


NOT_SUPPRESSED = lambda mid: ("{{%d.exist}}" % mid, "boolean:equal", "false")  # noqa: E731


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


def record_link(cfg: dict, record_id: str, obj: str = "0-1") -> str:
    return f"https://app.hubspot.com/contacts/{cfg['hubspot']['portal_id']}/record/{obj}/{record_id}"


def assoc(to_id: str, type_id: int) -> dict:
    return {"to": {"id": to_id}, "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": type_id}]}


def draft_ready_patch(after_send: str) -> str:
    return '{"sdr_status": "draft_ready", "sdr_after_send": "%s"}' % after_send


# ================================================================ 1. PROSPECTING

def s0_manual_intake(cfg: dict) -> dict:
    basis = cfg.get("legal", {}).get("lawful_basis", "legitimate_interest")
    body = """{
  "properties": {
    "firstname": {{6.json}},
    "lastname": {{7.json}},
    "email": "{{lower(trim(1.email))}}",
    "phone": "{{1.phone}}",
    "company": {{8.json}},
    "website": "{{1.website}}",
    "jobtitle": {{9.json}},
    "sdr_linkedin_url": "{{1.linkedin_url}}",
    "sdr_sms_consent": "{{ifempty(1.sms_consent; false)}}",
    "sdr_lead_source": "{{ifempty(1.source; manual)}}",
    "sdr_lawful_basis": "{{ifempty(1.lawful_basis; %s)}}",
    "sdr_status": "new"
  }
}""" % basis
    return blueprint("Sales 00 - Manual lead intake (webhook)", [
        {"id": 1, "module": "gateway:CustomWebHook", "version": 1, "parameters": {"maxResults": 1},
         "mapper": {}, "metadata": pos(0)},
        suppression_check(5, "1.email"),
        {"id": 3, "module": "gateway:WebhookRespond", "version": 1, "parameters": {},
         "mapper": {"status": 200, "body": "{\"ok\": true, \"suppressed\": {{5.exist}}}",
                    "headers": [{"key": "Content-Type", "value": "application/json"}]},
         "metadata": pos(3)},
        to_json(6, "{{1.first_name}}", filter=flt("Not on suppression list", NOT_SUPPRESSED(5))),
        to_json(7, "{{1.last_name}}"),
        to_json(8, "{{1.company}}"),
        to_json(9, "{{1.title}}"),
        hubspot_call(2, "POST", "/crm/v3/objects/contacts", body, onerror=[ignore(4)]),
        # speed-to-lead: people who asked to be contacted are the hottest leads; the draft follows within 15 min
        telegram(10, cfg, M(cfg, "🔥 Inbound lead: ", "🔥 Вхідний лід: ")
                 + "{{1.first_name}} {{1.last_name}}, {{1.title}}, {{1.company}}\n"
                 + M(cfg, "Reply within the hour: the dossier and a draft arrive in up to 15 minutes. Or call now: ",
                     "Відповідайте протягом години: досьє і чернетка прийдуть протягом 15 хвилин. Або подзвоніть зараз: ")
                 + "{{1.phone}}\n" + record_link(cfg, "{{2.body.id}}"),
                 filter=flt("Asked to be contacted", ("{{1.lawful_basis}}", "text:equal", "consent"))),
    ])


def s1_sourcing(cfg: dict, icp: dict) -> dict:
    search = dict(icp.get("apollo_search", {}))
    search["per_page"] = cfg["limits"]["new_leads_per_day"]
    body = json.dumps(search, ensure_ascii=False, indent=2)
    # random page so each day returns different people; duplicates are skipped anyway
    body = body[:-2] + ',\n  "page": {{floor(random * ' + str(cfg["limits"].get("search_pages", 20)) + ') + 1}}\n}'
    create = """{
  "properties": {
    "firstname": {{6.json}},
    "jobtitle": {{7.json}},
    "company": {{8.json}},
    "sdr_apollo_id": "{{2.id}}",
    "sdr_lead_source": "apollo",
    "sdr_lawful_basis": "%s",
    "sdr_status": "new"
  }
}""" % cfg.get("legal", {}).get("lawful_basis", "legitimate_interest")
    return blueprint("Sales 01 - Find leads in Apollo", [
        apollo_call(1, "/api/v1/mixed_people/api_search", body),
        iterator(2, "{{1.body.people}}"),
        hubspot_search(3, [{"propertyName": "sdr_apollo_id", "operator": "EQ", "value": "{{2.id}}"}], 1,
                       props=["sdr_apollo_id"]),
        suppression_check(5, "2.id", filter=flt("Not in HubSpot yet", ("{{3.body.total}}", "number:equal", "0"))),
        to_json(6, "{{2.first_name}}", filter=flt("Not on suppression list", NOT_SUPPRESSED(5))),
        to_json(7, "{{2.title}}"),
        to_json(8, "{{2.organization.name}}"),
        hubspot_call(4, "POST", "/crm/v3/objects/contacts", create),
    ])


def s2_enrich(cfg: dict, icp: dict, offers: dict) -> dict:
    lim = cfg["limits"]
    prompt = fill_prompt("01-dossier-and-drafts.md", base_vars(cfg, offers) | {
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
    "lastname": {{12.json}},
    "jobtitle": {{13.json}},
    "website": "{{ifempty(2.properties.website; 3.body.person.organization.website_url)}}",
    "sdr_linkedin_url": "{{ifempty(2.properties.sdr_linkedin_url; 3.body.person.linkedin_url)}}",
    "sdr_status": "%s"
  }
}""" % (verified, status)
    text = (M(cfg, "Draft ready to review: ", "Чернетка на перевірку: ")
            + "{{2.properties.firstname}} {{3.body.person.last_name}}, {{3.body.person.title}}, "
            "{{3.body.person.organization.name}}\n"
            + M(cfg, "Score", "Оцінка") + ": {{8.sdr_ai_score}}/10\n"
            + M(cfg, "Offer", "Пропозиція") + ": {{8.sdr_ai_offer}}\n"
            + M(cfg, "Why", "Чому") + ": {{8.sdr_ai_pain}}\n\n"
            + "{{8.sdr_draft_email_subject}}\n\n{{8.sdr_draft_email_body}}")
    enrich_route = [
        {"id": 4, "module": "http:MakeRequest", "version": 4, "parameters": {"authenticationType": "noAuth"},
         "mapper": {"url": "{{3.body.person.organization.website_url}}", "method": "get",
                    "headers": [], "queryParameters": [], "contentType": "", "parseResponse": False},
         "metadata": pos(4), "filter": flt("Not suppressed", NOT_SUPPRESSED(30)),
         "onerror": [{"id": 22, "module": "builtin:Resume", "version": 1, "parameters": {},
                      "mapper": {}, "metadata": pos(22, 1)}]},
        to_json(5, "{{3.body.person}}"),
        claude(6, prompt, cfg),
        set_var(7, "dossier", claude_text(6)),
        parse_json(8, "{{7.dossier}}"),
        patch_contact(9, "{{2.id}}", "{{7.dossier}}"),
        to_json(12, "{{ifempty(2.properties.lastname; 3.body.person.last_name)}}"),
        to_json(13, "{{ifempty(3.body.person.title; 2.properties.jobtitle)}}"),
        hubspot_call(10, "PATCH", "/crm/v3/objects/contacts/{{2.id}}", update),
        telegram(11, cfg, text, buttons="{{2.id}}", filter=flt(
            "Worth contacting",
            ("{{8.sdr_ai_score}}", "number:greaterorequal", str(lim["min_score"])),
            (verified, "exist", None),
        )),
    ]
    suppressed_route = [
        patch_contact(31, "{{2.id}}", '{"sdr_status": "do_not_contact"}',
                      filter=flt("On suppression list", ("{{30.exist}}", "boolean:equal", "true"))),
    ]
    return blueprint("Sales 02 - Enrich, AI dossier and drafts", [
        hubspot_search(1, [{"propertyName": "sdr_status", "operator": "EQ", "value": "new"}], lim["enrich_per_run"]),
        iterator(2, "{{1.body.results}}"),
        apollo_call(3, "/api/v1/people/match", match, onerror=[
            patch_contact(20, "{{2.id}}", '{"sdr_status": "error"}'), ignore(21)]),
        suppression_check(30, "3.body.person.email"),
        router(32, enrich_route, suppressed_route),
    ])


# ================================================================ 2. OUTREACH (the only sending scenario)

def s3_send(cfg: dict) -> dict:
    lim = cfg["limits"]
    dmin, dmax = lim["delay_min_seconds"], lim["delay_max_seconds"]
    d1, d2 = (lim["followup_days"] + [4, 4])[:2]
    after = "3.properties.sdr_after_send"
    step_next = "parseNumber(ifempty(3.properties.sdr_step; 0)) + 1"
    next_date = ("if(" + step_next + " < " + str(lim["max_steps"]) + "; formatDate(addDays(now; if(" + step_next +
                 " = 1; " + str(d1) + "; " + str(d2) + ")); YYYY-MM-DD; UTC); emptystring)")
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
    # Cold sequence (sdr_after_send empty): count the step and plan the follow-up.
    # Any other approved email (reply, after-call, onboarding, check-in): status becomes sdr_after_send.
    mark_sent = """{
  "properties": {
    "sdr_status": "{{ifempty(%s; sent)}}",
    "sdr_after_send": "",
    "sdr_step": "{{if(%s; ifempty(3.properties.sdr_step; 0); %s)}}",
    "sdr_last_sent_date": "%s",
    "sdr_next_followup_date": "{{if(%s; emptystring; %s)}}"
  }
}""" % (after, after, step_next, TODAY_ISO, after, next_date)
    sms = cfg.get("sms", {})
    flow = [
        hubspot_search(1, [{"propertyName": "sdr_last_sent_date", "operator": "EQ", "value": TODAY_MS}], 1,
                       props=["sdr_last_sent_date"]),
        hubspot_search(12, [{"propertyName": "sdr_status", "operator": "EQ", "value": "bounced"},
                            {"propertyName": "lastmodifieddate", "operator": "GTE", "value": day_ms(-7)}], 1,
                       props=["sdr_status"]),
        hubspot_search(2, [{"propertyName": "sdr_status", "operator": "EQ", "value": "approved"}],
                       lim["emails_per_run"],
                       filter=flt("Under the daily cap and bounce guard",
                                  ("{{1.body.total}}", "number:less", str(lim["emails_per_day"])),
                                  ("{{12.body.total}}", "number:less", str(lim.get("max_bounces_per_week", 4))))),
        iterator(3, "{{2.body.results}}"),
        set_var(11, "footer", footer_html(cfg)),
        {"id": 4, "module": "util:FunctionSleep", "version": 1, "parameters": {},
         "mapper": {"duration": "{{floor(random * %d) + %d}}" % (max(dmax - dmin, 1), dmin)}, "metadata": pos(4)},
        to_json(5, "{{3.properties.sdr_draft_email_subject}}"),
        to_json(6, "{{3.properties.sdr_draft_email_body}}"),
        {"id": 7, "module": "google-email:ActionSendEmail", "version": 2, "parameters": {},
         "mapper": {"to": ["{{3.properties.email}}"], "subject": "{{3.properties.sdr_draft_email_subject}}",
                    # The GDPR Art. 14 footer goes on every cold email; ongoing conversations get a clean signature.
                    "html": "{{replace(3.properties.sdr_draft_email_body; /\\n/g; <br>)}}"
                            "{{if(%s; emptystring; 11.footer)}}" % after},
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
            "filter": flt("Consent given, first cold touch only",
                          ("{{3.properties.sdr_sms_consent}}", "text:equal", "true"),
                          ("{{3.properties.phone}}", "exist", None),
                          ("{{3.properties.sdr_draft_sms}}", "exist", None),
                          ("{{3.properties.sdr_after_send}}", "notexist", None),
                          ("{{ifempty(3.properties.sdr_step; 0)}}", "number:equal", "0")),
        })
    return blueprint("Sales 03 - Send approved emails", flow)


def s4_followups(cfg: dict) -> dict:
    lim = cfg["limits"]
    prompt = fill_prompt("02-follow-up.md", base_vars(cfg) | {"FOLLOWUP_MAX_WORDS": lim["followup_max_words"]}, {
        "STEP": "{{2.properties.sdr_step}}", "PREV_SUBJECT": "{{2.properties.sdr_draft_email_subject}}",
        "PREV_BODY": "{{2.properties.sdr_draft_email_body}}", "SUMMARY": "{{2.properties.sdr_ai_summary}}",
        "PAIN": "{{2.properties.sdr_ai_pain}}", "OFFER": "{{2.properties.sdr_ai_offer}}",
    })
    filters = [
        {"propertyName": "sdr_status", "operator": "EQ", "value": "sent"},
        {"propertyName": "sdr_next_followup_date", "operator": "LTE", "value": TODAY_MS},
        {"propertyName": "sdr_step", "operator": "LT", "value": str(lim["max_steps"])},
    ]
    text = (M(cfg, "Follow-up draft ready: ", "Чернетка фоллоу-апу: ")
            + "{{2.properties.firstname}} {{2.properties.lastname}} ({{2.properties.company}}), "
            + M(cfg, "step", "крок") + " {{2.properties.sdr_step}}\n"
            + "\n{{5.sdr_draft_email_subject}}\n\n{{5.sdr_draft_email_body}}")
    return blueprint("Sales 04 - Draft follow-ups", [
        hubspot_search(1, filters, 50),
        iterator(2, "{{1.body.results}}"),
        claude(3, prompt, cfg),
        set_var(4, "followup", claude_text(3)),
        parse_json(5, "{{4.followup}}"),
        patch_contact(6, "{{2.id}}", "{{4.followup}}"),
        patch_contact(7, "{{2.id}}", '{"sdr_status": "draft_ready"}'),
        telegram(8, cfg, text, buttons="{{2.id}}"),
    ])


# ================================================================ 3. INBOX

def s5_replies(cfg: dict) -> dict:
    life = cfg.get("lifecycle", {})
    c = "10"  # the matched contact (iterator)
    prompt = fill_prompt("03-reply-classifier.md", base_vars(cfg), {
        "IS_CUSTOMER": "{{ifempty(%s.properties.sales_is_customer; no)}}" % c,
        "SUMMARY": "{{%s.properties.sdr_ai_summary}}" % c, "OFFER": "{{%s.properties.sdr_ai_offer}}" % c,
        "LAST_SUBJECT": "{{%s.properties.sdr_draft_email_subject}}" % c,
        "LAST_BODY": "{{%s.properties.sdr_draft_email_body}}" % c,
        "FROM": "{{1.from.name}} <{{1.from.address}}>", "SUBJECT": "{{1.subject}}",
        "BODY": "{{substring(ifempty(1.text; stripHTML(1.html)); 0; 4000)}}",
    })
    cust = is_customer(c)
    status = ("{{switch(5.category; unsubscribe; do_not_contact; gdpr_request; gdpr_request; "
              f"not_interested; if({cust}; customer; not_interested); not_now; if({cust}; customer; nurture); "
              "draft_ready)}}")
    patch = """{
  "sdr_status": "%s",
  "sdr_after_send": "{{if(%s; customer; in_conversation)}}",
  "sdr_next_followup_date": "",
  "sdr_last_reply_summary": {{6.json}},
  "sdr_draft_email_subject": {{7.json}},
  "sdr_draft_email_body": {{8.json}}
}""" % (status, cust)
    deal = json.dumps({
        "properties": {"dealname": "{{ifempty(%s.properties.company; 1.from.address)}}" % c,
                       "pipeline": cfg["hubspot"]["deal_pipeline_id"],
                       "dealstage": cfg["hubspot"]["deal_stage_new"]},
        "associations": [assoc("{{%s.id}}" % c, 3)],
    }, ensure_ascii=False, indent=2)
    nurture = ('{"sales_touch_reason": "nurture", "sales_next_touch_date": "%s"}'
               % day_iso(life.get("nurture_days", 90)))
    text = (M(cfg, "Reply", "Відповідь") + ": {{5.category}}, {{1.from.name}} <{{1.from.address}}>\n{{5.summary}}\n"
            "{{if(5.category = gdpr_request; "
            + M(cfg, "GDPR request. Answer within 1 month. To erase set status Erase confirmed",
                "Запит GDPR. Відповісти протягом 1 місяця. Щоб видалити, поставте статус Erase confirmed")
            + "; emptystring)}}"
            "\n{{5.reply_body}}")
    not_blocked = [
        {"propertyName": "email", "operator": "EQ", "value": "{{lower(1.from.address)}}"},
        {"propertyName": "sdr_status", "operator": "HAS_PROPERTY"},
        {"propertyName": "sdr_status", "operator": "NOT_IN", "values": BLOCKED},
    ]
    customer = [
        {"propertyName": "email", "operator": "EQ", "value": "{{lower(1.from.address)}}"},
        {"propertyName": "sales_is_customer", "operator": "EQ", "value": "yes"},
    ]
    return blueprint("Sales 05 - Inbox: classify replies and draft answers", [
        {"id": 1, "module": "google-email:TriggerNewEmail", "version": 2,
         "parameters": {"folder": "INBOX", "searchType": "gmail",
                        "xGmRaw": "in:inbox -from:me -category:promotions -category:social newer_than:2d",
                        "markSeen": False, "maxResults": 20},
         "mapper": {}, "metadata": pos(1)},
        hubspot_search(2, None, 1, groups=[not_blocked, customer]),
        iterator(10, "{{2.body.results}}"),
        claude(3, prompt, cfg),
        set_var(4, "reply", claude_text(3)),
        parse_json(5, "{{4.reply}}"),
        to_json(6, "{{5.summary}}", filter=flt("Not an auto-reply", ("{{5.category}}", "text:notequal", "out_of_office"))),
        to_json(7, "{{5.reply_subject}}"),
        to_json(8, "{{5.reply_body}}"),
        router(9,
               [patch_contact(11, "{{%s.id}}" % c, patch), telegram(12, cfg, text, buttons="{{%s.id}}" % c)],
               [patch_contact(13, "{{%s.id}}" % c, '{"cs_nps": "{{5.nps}}"}',
                              filter=flt("Has an NPS score", ("{{5.nps}}", "exist", None)))],
               [hubspot_call(14, "POST", "/crm/v3/objects/deals", deal,
                             filter=flt("First interested reply from a prospect",
                                        ("{{5.category}}", "text:equal", "interested"),
                                        ("{{%s.properties.sdr_status}}" % c, "text:equal", "sent"),
                                        ("{{ifempty(%s.properties.sales_is_customer; no)}}" % c, "text:notequal", "yes")))],
               [patch_contact(15, "{{%s.id}}" % c, nurture,
                              filter=flt("Not now: come back later",
                                         ("{{5.category}}", "text:equal", "not_now"),
                                         ("{{ifempty(%s.properties.sales_is_customer; no)}}" % c, "text:notequal", "yes")))],
               [suppression_add(16, "1.from.address", "opt_out")
                | {"filter": flt("Opted out", ("{{5.category}}", "text:equal", "unsubscribe"))}],
               [patch_contact(17, "{{%s.id}}" % c, '{"sales_touch_reason": "referral", "sales_next_touch_date": "%s"}'
                              % TODAY_ISO, filter=flt("Promoter: NPS 9-10", ("{{5.nps}}", "number:greaterorequal", "9")))],
               [patch_contact(18, "{{%s.id}}" % c, '{"sales_touch_reason": "recovery", "sales_next_touch_date": "%s"}'
                              % TODAY_ISO, filter=flt("Detractor: NPS 0-6", ("{{5.nps}}", "exist", None),
                                                      ("{{5.nps}}", "number:lessorequal", "6"))),
                telegram(19, cfg, M(cfg, "⚠️ Churn risk: {{1.from.name}} gave NPS {{5.nps}}. {{5.summary}}\n"
                                         "A recovery email draft comes tomorrow morning; consider calling today.\n",
                                    "⚠️ Ризик втрати клієнта: {{1.from.name}} поставив NPS {{5.nps}}. {{5.summary}}\n"
                                    "Чернетка листа прийде завтра зранку, але краще подзвонити сьогодні.\n")
                         + record_link(cfg, "{{%s.id}}" % c))],
               ),
    ])


# ================================================================ 4. MEETINGS AND CALLS

def s6_meeting_booked(cfg: dict, offers: dict) -> dict:
    prompt = fill_prompt("04-call-brief.md", base_vars(cfg, offers), {
        "MEETING": "{{1.payload.scheduled_event.name}}, {{1.payload.scheduled_event.start_time}}. "
                   "Their answers in the booking form: {{8.json}}",
        "CONTACT_JSON": "{{6.json}}",
    })
    upsert = """{
  "inputs": [{
    "idProperty": "email",
    "id": "{{lower(trim(1.payload.email))}}",
    "properties": {
      "email": "{{lower(trim(1.payload.email))}}",
      "sdr_status": "meeting_booked",
      "sales_next_meeting": "{{formatDate(1.payload.scheduled_event.start_time; x)}}"
    }
  }]
}"""
    cid = "{{get(get(2.body.results; 1); id)}}"
    meeting = """{
  "properties": {
    "hs_timestamp": "{{1.payload.scheduled_event.start_time}}",
    "hs_meeting_title": {{9.json}},
    "hs_meeting_start_time": "{{1.payload.scheduled_event.start_time}}",
    "hs_meeting_end_time": "{{1.payload.scheduled_event.end_time}}",
    "hs_meeting_outcome": "SCHEDULED"
  },
  "associations": [%s]
}""" % json.dumps(assoc(cid, 200))
    text = (M(cfg, "Meeting booked: ", "Новий запис на зустріч: ") + "{{1.payload.name}} <{{1.payload.email}}>, "
            "{{formatDate(1.payload.scheduled_event.start_time; DD.MM HH:mm)}}\n\n" + claude_text(7) + "\n"
            + record_link(cfg, cid))
    return blueprint("Sales 06 - Meeting booked: CRM + pre-call brief (Calendly webhook)", [
        {"id": 1, "module": "gateway:CustomWebHook", "version": 1, "parameters": {"maxResults": 1},
         "mapper": {}, "metadata": pos(0)},
        hubspot_call(2, "POST", "/crm/v3/objects/contacts/batch/upsert", upsert,
                     filter=flt("New booking", ("{{1.event}}", "text:equal", "invitee.created"))),
        to_json(9, "{{1.payload.scheduled_event.name}}: {{1.payload.name}}"),
        hubspot_call(3, "POST", "/crm/v3/objects/meetings", meeting),
        get_contact(5, cid),
        to_json(6, "{{5.body.properties}}"),
        to_json(8, "{{1.payload.questions_and_answers}}"),
        claude(7, prompt, cfg),
        to_json(10, claude_text(7)),
        patch_contact(11, cid, '{"sdr_call_brief": {{10.json}}}'),
        telegram(12, cfg, text),
    ])


def s7_after_call(cfg: dict) -> dict:
    prompt = fill_prompt("05-after-call.md", base_vars(cfg), {
        "CONTACT_JSON": "{{3.json}}", "NOTES": "{{2.properties.sdr_call_notes}}",
    })
    text = (M(cfg, "Call processed: ", "Дзвінок оброблено: ")
            + "{{2.properties.firstname}} {{2.properties.lastname}} ({{2.properties.company}})\n"
            + M(cfg, "Next steps", "Наступні кроки") + ":\n{{6.sdr_next_steps}}\n"
            + "\n{{6.sdr_draft_email_subject}}\n\n{{6.sdr_draft_email_body}}\n"
            + record_link(cfg, "{{2.id}}"))
    return blueprint("Sales 07 - After the call: summary, next steps, follow-up draft", [
        hubspot_search(1, [{"propertyName": "sdr_status", "operator": "EQ", "value": "call_done"}], 10),
        iterator(2, "{{1.body.results}}"),
        to_json(3, "{{2.properties}}"),
        claude(4, prompt, cfg),
        set_var(5, "call", claude_text(4)),
        parse_json(6, "{{5.call}}"),
        patch_contact(7, "{{2.id}}", "{{5.call}}"),
        patch_contact(8, "{{2.id}}", draft_ready_patch("{{if(%s; customer; in_conversation)}}" % is_customer("2"))),
        telegram(9, cfg, text, buttons="{{2.id}}"),
    ])


# ================================================================ 5. DEALS

def open_deal_filters(cfg: dict) -> list[dict]:
    return [{"propertyName": "dealstage", "operator": "NOT_IN", "values": cfg["hubspot"]["deal_stages_closed"]}]


def s8_deal_coach(cfg: dict, offers: dict) -> dict:
    life = cfg.get("lifecycle", {})
    days = life.get("stalled_deal_days", 14)
    prompt = fill_prompt("13-deal-coach.md", base_vars(cfg, offers), {"DEAL_JSON": "{{5.json}}", "CONTACT_JSON": "{{6.json}}"})
    filters = open_deal_filters(cfg) + [
        {"propertyName": "hs_lastmodifieddate", "operator": "LT", "value": day_ms(-days)}]
    cid = "{{4.id}}"
    patch = """{
  "sdr_draft_email_subject": {{10.json}},
  "sdr_draft_email_body": {{11.json}},
  "sdr_status": "draft_ready",
  "sdr_after_send": "{{if(%s; customer; in_conversation)}}"
}""" % is_customer("4.body")
    text = (M(cfg, "🧭 Stalled deal: ", "🧭 Угода без руху: ") + "{{2.properties.dealname}} "
            "({{ifempty(2.properties.amount; ?)}}, " + M(cfg, "quiet since", "без руху з")
            + " {{formatDate(2.properties.hs_lastmodifieddate; DD.MM)}})\n"
            + M(cfg, "Risk", "Ризик") + ": {{9.risk}}\n"
            + M(cfg, "Next step", "Наступний крок") + ": {{9.next_action}}\n\n"
            + M(cfg, "Nudge email for ", "Лист для ") + "{{4.body.properties.firstname}}:\n"
            "{{9.sdr_draft_email_subject}}\n\n{{9.sdr_draft_email_body}}\n"
            + record_link(cfg, "{{2.id}}", "0-3"))
    return blueprint("Sales 08 - AI deal coach for stalled deals", [
        hubspot_search(1, filters, life.get("deal_coach_per_day", 5), props=DEAL_PROPS, obj="deals",
                       sort="hs_lastmodifieddate", direction="ASCENDING"),
        iterator(2, "{{1.body.results}}"),
        *deal_contact_steps(3, "2"),
        to_json(5, "{{2.properties}}",
                filter=flt("Contact free for a new draft",
                           ("{{4.body.properties.sdr_status}}", "text:notequal", "draft_ready"),
                           ("{{4.body.properties.sdr_status}}", "text:notequal", "approved"),
                           ("{{4.body.properties.sdr_status}}", "text:notequal", "do_not_contact"),
                           ("{{4.body.properties.sdr_status}}", "text:notequal", "gdpr_request"))),
        to_json(6, "{{4.body.properties}}"),
        claude(7, prompt, cfg),
        set_var(8, "coach", claude_text(7)),
        parse_json(9, "{{8.coach}}"),
        to_json(10, "{{9.sdr_draft_email_subject}}"),
        to_json(11, "{{9.sdr_draft_email_body}}"),
        patch_contact(12, cid, patch),
        # touching the deal restarts its "stalled" clock, so it is coached again only after another quiet period
        hubspot_call(13, "PATCH", "/crm/v3/objects/deals/{{2.id}}",
                     '{"properties": {"sales_last_coached": "%s"}}' % TODAY_ISO),
        telegram(14, cfg, text, buttons=cid),
    ])

def deal_contact_steps(first_id: int, deal_ref: str) -> list[dict]:
    """deal -> first associated contact. Output: {{first_id+1}} = contact GET."""
    a, g = first_id, first_id + 1
    return [
        hubspot_call(a, "GET", "/crm/v4/objects/deals/{{%s.id}}/associations/contacts" % deal_ref),
        get_contact(g, "{{get(get(%d.body.results; 1); toObjectId)}}" % a,
                    filter=flt("Deal has a contact", ("{{length(%d.body.results)}}" % a, "number:greater", "0"))),
    ]


def s9_proposal(cfg: dict, offers: dict) -> dict:
    prompt = fill_prompt("06-proposal.md", base_vars(cfg, offers), {"DEAL_JSON": "{{5.json}}", "CONTACT_JSON": "{{6.json}}"})
    text = (M(cfg, "Proposal draft ready for {{2.properties.dealname}}. Review and edit it in the deal "
                   "(field: Proposal draft), then send it yourself.\n",
                   "Чернетка КП для {{2.properties.dealname}} готова. Перегляньте і відредагуйте її в угоді "
                   "(поле Proposal draft), потім надішліть самі.\n") + record_link(cfg, "{{2.id}}", "0-3"))
    return blueprint("Sales 09 - Proposal draft for a deal", [
        hubspot_search(1, [{"propertyName": "sales_proposal_status", "operator": "EQ", "value": "requested"}], 5,
                       props=DEAL_PROPS, obj="deals"),
        iterator(2, "{{1.body.results}}"),
        *deal_contact_steps(3, "2"),
        to_json(5, "{{2.properties}}"),
        to_json(6, "{{4.body.properties}}"),
        claude(7, prompt, cfg),
        to_json(8, claude_text(7)),
        hubspot_call(9, "PATCH", "/crm/v3/objects/deals/{{2.id}}",
                     '{"properties": {"sales_proposal_draft": {{8.json}}, "sales_proposal_status": "draft_ready"}}'),
        telegram(10, cfg, text),
    ])


# ================================================================ 6. POST-SALE

def s10_won_onboarding(cfg: dict) -> dict:
    life = cfg.get("lifecycle", {})
    steps = "\n".join(f"- {s}" for s in cfg.get("onboarding_steps", []))
    prompt = fill_prompt("07-onboarding-welcome.md", base_vars(cfg) | {"ONBOARDING_STEPS": steps},
                         {"DEAL_JSON": "{{5.json}}", "CONTACT_JSON": "{{6.json}}"})
    cid = "{{4.id}}"
    customer = """{
  "sdr_status": "draft_ready",
  "sdr_after_send": "customer",
  "sales_is_customer": "yes",
  "lifecyclestage": "customer",
  "sales_touch_reason": "checkin",
  "sales_next_touch_date": "%s"
}""" % day_iso(life.get("checkin_first_days", 14))
    task = """{
  "properties": {
    "hs_timestamp": "{{formatDate(addDays(now; 1); YYYY-MM-DDTHH:mm:ss.SSS; UTC)}}Z",
    "hs_task_subject": {{11.json}},
    "hs_task_body": "Onboarding checklist is in the welcome email draft.",
    "hs_task_status": "NOT_STARTED",
    "hs_task_priority": "HIGH"
  },
  "associations": [%s]
}""" % json.dumps(assoc(cid, 204))
    text = (M(cfg, "Deal won: {{2.properties.dealname}}. Welcome email draft is ready for ",
                   "Угоду виграно: {{2.properties.dealname}}. Вітальний лист готовий для ")
            + "{{4.body.properties.firstname}} {{4.body.properties.lastname}}.\n\n"
            "{{9.sdr_draft_email_subject}}\n\n{{9.sdr_draft_email_body}}\n"
            + record_link(cfg, cid))
    return blueprint("Sales 10 - Deal won: onboarding", [
        hubspot_search(1, [
            {"propertyName": "dealstage", "operator": "EQ", "value": cfg["hubspot"]["deal_stage_won"]},
            {"propertyName": "sales_onboarding_started", "operator": "NOT_HAS_PROPERTY"},
        ], 10, props=DEAL_PROPS, obj="deals"),
        iterator(2, "{{1.body.results}}"),
        *deal_contact_steps(3, "2"),
        to_json(5, "{{2.properties}}"),
        to_json(6, "{{4.body.properties}}"),
        claude(7, prompt, cfg),
        set_var(8, "welcome", claude_text(7)),
        parse_json(9, "{{8.welcome}}"),
        patch_contact(10, cid, "{{8.welcome}}"),
        patch_contact(12, cid, customer),
        to_json(11, "Kick-off: {{2.properties.dealname}}"),
        hubspot_call(13, "POST", "/crm/v3/objects/tasks", task),
        hubspot_call(14, "PATCH", "/crm/v3/objects/deals/{{2.id}}",
                     '{"properties": {"sales_onboarding_started": "true"}}'),
        telegram(15, cfg, text, buttons=cid),
    ])


def s11_touches(cfg: dict) -> dict:
    life = cfg.get("lifecycle", {})
    interval = life.get("checkin_interval_days", 90)
    prompt = fill_prompt("08-scheduled-touch.md", base_vars(cfg), {
        "REASON": "{{2.properties.sales_touch_reason}}", "CONTACT_JSON": "{{3.json}}"})
    reason = "2.properties.sales_touch_reason"
    nxt = """{
  "sdr_status": "draft_ready",
  "sdr_after_send": "{{if(%s = nurture; nurture; if(%s = winback; nurture; customer))}}",
  "sales_touch_reason": "{{switch(%s; checkin; nps; nps; checkin; renewal; checkin; referral; checkin; recovery; checkin; emptystring)}}",
  "sales_next_touch_date": "{{if(%s = nurture; emptystring; if(%s = winback; emptystring; %s))}}"
}""" % (reason, reason, reason, reason, reason, day_iso(interval, wrap=False))
    text = (M(cfg, "Draft ready", "Чернетка готова") + " ({{2.properties.sales_touch_reason}}): "
            "{{2.properties.firstname}} {{2.properties.lastname}}, {{2.properties.company}}\n\n"
            "{{6.sdr_draft_email_subject}}\n\n{{6.sdr_draft_email_body}}\n"
            + record_link(cfg, "{{2.id}}"))
    return blueprint("Sales 11 - Check-ins, NPS, renewals and nurture drafts", [
        hubspot_search(1, [
            {"propertyName": "sales_next_touch_date", "operator": "LTE", "value": TODAY_MS},
            {"propertyName": "sales_touch_reason", "operator": "HAS_PROPERTY"},
            {"propertyName": "sdr_status", "operator": "NOT_IN", "values": BLOCKED + ["draft_ready", "approved"]},
        ], 20),
        iterator(2, "{{1.body.results}}"),
        to_json(3, "{{2.properties}}"),
        claude(4, prompt, cfg),
        set_var(5, "touch", claude_text(4)),
        parse_json(6, "{{5.touch}}"),
        patch_contact(7, "{{2.id}}", "{{5.touch}}"),
        patch_contact(8, "{{2.id}}", nxt),
        telegram(9, cfg, text, buttons="{{2.id}}"),
    ])


def s11b_renewals(cfg: dict) -> dict:
    n = cfg.get("lifecycle", {}).get("renewal_notice_days", 60)
    return blueprint("Sales 11b - Renewal radar", [
        hubspot_search(1, [
            {"propertyName": "sales_renewal_date", "operator": "EQ", "value": day_ms(n)},
        ], 50, props=DEAL_PROPS, obj="deals"),
        iterator(2, "{{1.body.results}}"),
        hubspot_call(3, "GET", "/crm/v4/objects/deals/{{2.id}}/associations/contacts"),
        patch_contact(4, "{{get(get(3.body.results; 1); toObjectId)}}",
                      '{"sales_touch_reason": "renewal", "sales_next_touch_date": "%s"}' % TODAY_ISO,
                      filter=flt("Deal has a contact", ("{{length(3.body.results)}}", "number:greater", "0"))),
        telegram(5, cfg, M(cfg, "Renewal in %d days: {{2.properties.dealname}}. A renewal email draft will be prepared.\n",
                           "Продовження через %d днів: {{2.properties.dealname}}. Чернетку листа буде підготовлено.\n") % n
                 + record_link(cfg, "{{2.id}}", "0-3")),
    ])


# ================================================================ 7. GDPR

def s12_gdpr_erase(cfg: dict) -> dict:
    return blueprint("Sales 12 - GDPR: erase confirmed contacts", [
        hubspot_search(1, [{"propertyName": "sdr_status", "operator": "EQ", "value": "erase_confirmed"}], 20,
                       props=["email", "sdr_apollo_id"]),
        iterator(2, "{{1.body.results}}"),
        # keep only a one-way hash, so the person is never re-imported (Art. 17(3) + Art. 21 objection)
        suppression_add(3, "ifempty(2.properties.email; 2.id)", "erased"),
        suppression_add(4, "ifempty(2.properties.sdr_apollo_id; 2.id)", "erased"),
        hubspot_call(5, "POST", "/crm/v3/objects/contacts/gdpr-delete", '{"objectId": "{{2.id}}"}'),
        telegram(6, cfg, M(cfg, "GDPR erasure done for HubSpot record {{2.id}} on %s. "
                                "Only a one-way hash remains on the suppression list. "
                                "Confirm to the person by email and delete the request email.",
                                "Видалення за GDPR виконано для запису HubSpot {{2.id}}, %s. "
                                "У стоп-листі лишився тільки незворотний хеш. "
                                "Підтвердіть людині листом і видаліть лист із запитом.") % TODAY_ISO),
    ])


def s12b_retention(cfg: dict) -> dict:
    life = cfg.get("lifecycle", {})
    stale = [
        {"propertyName": "sdr_status", "operator": "IN", "values": ["new", "draft_ready", "no_email", "error"]},
        {"propertyName": "createdate", "operator": "LT", "value": day_ms(-life.get("uncontacted_days", 30))},
    ]
    closed = [
        {"propertyName": "sdr_status", "operator": "IN", "values": ["not_interested", "disqualified", "rejected"]},
        {"propertyName": "lastmodifieddate", "operator": "LT", "value": day_ms(-life.get("retention_days", 180))},
    ]
    line = "- {{2.properties.firstname}} {{2.properties.lastname}}, {{2.properties.company}} ({{2.properties.sdr_status}}) " \
           + record_link(cfg, "{{2.id}}")
    return blueprint("Sales 12b - GDPR: weekly retention review", [
        hubspot_search(1, None, 50, groups=[stale, closed]),
        iterator(2, "{{1.body.results}}"),
        patch_contact(3, "{{2.id}}", '{"sdr_status": "retention_review"}'),
        text_agg(4, 2, line),
        telegram(5, cfg, M(cfg, "Retention review ({{1.body.total}} contacts). Data minimisation: for each, set status "
                                "Erase confirmed to delete, or set it back with a reason to keep.\n{{4.text}}",
                                "Перегляд строків зберігання ({{1.body.total}} контактів). Для кожного: статус "
                                "Erase confirmed, щоб видалити, або поверніть попередній статус, якщо є причина зберігати.\n{{4.text}}"),
                 filter=flt("Any", ("{{1.body.total}}", "number:greater", "0"))),
    ])


# ================================================================ 8. ASSISTANT

def s13_assistant(cfg: dict) -> dict:
    my_chat = str(cfg["telegram"]["chat_id"])
    intent = fill_prompt("09-assistant-intent.md", {}, {"TEXT": "{{1.message.text}}"})
    answer = fill_prompt("10-assistant-answer.md", base_vars(cfg), {"QUESTION": "{{1.message.text}}", "RECORDS": "{{11.json}}"})
    today = fill_prompt("10-assistant-answer.md", base_vars(cfg), {
        "QUESTION": M(cfg, "What needs my attention today? Group by: replies to answer, drafts to approve, meetings, GDPR.",
                      "Що потребує моєї уваги сьогодні? Згрупуй: відповіді, чернетки на погодження, зустрічі, GDPR."),
        "RECORDS": "{{31.json}}"})
    pipeline = fill_prompt("10-assistant-answer.md", base_vars(cfg), {
        "QUESTION": M(cfg, "Summarize my open pipeline: count and total amount by stage, the 3 deals to push this week and why.",
                      "Підсумуй мою відкриту воронку: кількість і суму за етапами, 3 угоди, які варто штовхнути цього тижня, і чому."),
        "RECORDS": "{{71.json}}"})
    draft = fill_prompt("11-assistant-draft.md", base_vars(cfg), {"INSTRUCTION": "{{4.instruction}}",
                                                                  "CONTACT_JSON": "{{22.json}}"})
    redo = fill_prompt("11-assistant-draft.md", base_vars(cfg), {
        "INSTRUCTION": "Rewrite the current draft from the record (sdr_draft_email_subject and sdr_draft_email_body): "
                       "shorter, more specific to this person, warmer. Same language, same facts, same call to action.",
        "CONTACT_JSON": "{{84.json}}"})
    chat = "{{1.message.chat.id}}"
    cb_chat = "{{1.callback_query.message.chat.id}}"
    ctx_props = ["firstname", "lastname", "email", "company", "jobtitle", "sdr_status", "sdr_ai_score",
                 "sdr_ai_summary", "sdr_last_reply_summary", "sdr_next_steps", "sales_is_customer", "sales_next_meeting"]
    act = lambda a: flt(a, ("{{4.action}}", "text:equal", a))  # noqa: E731
    cb = lambda a: flt(a, ("{{80.action}}", "text:equal", a),  # noqa: E731
                       ("{{81.body.properties.sdr_status}}", "text:equal", "draft_ready"))
    help_text = M(cfg, "I can do:\n- find <name, company or email>\n- draft <name>: <what to write>\n"
                       "- note <name>: <call notes> (recap email follows)\n- approve <HubSpot contact ID>\n"
                       "- today\n- pipeline\nOr just press the buttons under a draft. Nothing is sent without your approval.",
                  "Що я вмію:\n- find <ім'я, компанія або email>: знайти і розповісти\n"
                  "- draft <ім'я>: <що написати>: чернетка листа\n- note <ім'я>: <нотатки дзвінка>: збережу і підготую лист-підсумок\n"
                  "- approve <ID контакту>: погодити чернетку\n- today: що зробити сьогодні\n- pipeline: огляд угод\n"
                  "Або просто натискайте кнопки під чернеткою. Без вашого погодження нічого не надсилається.")
    text_route = [
        claude(2, intent, cfg, filter=flt("A text message from my chat", ("{{1.message.text}}", "exist", None),
                                          ("{{1.message.chat.id}}", "text:equal", my_chat))),
        set_var(3, "intent", claude_text(2)),
        parse_json(4, "{{3.intent}}"),
        router(5,
               [hubspot_search(10, None, 5, props=ctx_props, query="{{4.query}}", filter=act("find")),
                to_json(11, "{{10.body.results}}"),
                claude(12, answer, cfg),
                telegram(13, cfg, claude_text(12), chat=chat)],
               [hubspot_search(20, None, 1, query="{{4.query}}", filter=act("draft")),
                iterator(21, "{{20.body.results}}"),
                to_json(22, "{{21.properties}}"),
                claude(23, draft, cfg),
                set_var(24, "draft", claude_text(23)),
                parse_json(25, "{{24.draft}}"),
                patch_contact(26, "{{21.id}}", "{{24.draft}}"),
                patch_contact(27, "{{21.id}}", draft_ready_patch(
                    "{{if(%s; customer; in_conversation)}}" % is_customer("21"))),
                telegram(28, cfg, M(cfg, "Draft for ", "Чернетка для ")
                         + "{{21.properties.firstname}} {{21.properties.lastname}}:\n\n"
                         "{{25.sdr_draft_email_subject}}\n\n{{25.sdr_draft_email_body}}", chat=chat, buttons="{{21.id}}")],
               [hubspot_search(30, [{"propertyName": "sdr_status", "operator": "IN",
                                     "values": ["draft_ready", "in_conversation", "meeting_booked", "gdpr_request"]}],
                               30, props=ctx_props, filter=act("today")),
                to_json(31, "{{30.body.results}}"),
                claude(32, today, cfg),
                telegram(33, cfg, claude_text(32), chat=chat)],
               [get_contact(40, "{{4.query}}", filter=flt("approve with a numeric ID",
                                                          ("{{4.action}}", "text:equal", "approve"),
                                                          ("{{4.query}}", "text:pattern", "^[0-9]+$"))),
                patch_contact(41, "{{4.query}}", '{"sdr_status": "approved"}',
                              filter=flt("Only a draft waiting for review",
                                         ("{{40.body.properties.sdr_status}}", "text:equal", "draft_ready"))),
                telegram(42, cfg, M(cfg, "Approved: ", "Погоджено: ")
                         + "{{40.body.properties.firstname}} {{40.body.properties.lastname}}. "
                         + M(cfg, "It goes out in the next send window, within the daily limit.",
                             "Лист піде в найближче робоче вікно, в межах денного ліміту."), chat=chat)],
               [hubspot_search(60, None, 1, props=ctx_props, query="{{4.query}}", filter=act("note")),
                iterator(61, "{{60.body.results}}"),
                to_json(62, "{{4.instruction}}"),
                patch_contact(63, "{{61.id}}", '{"sdr_call_notes": {{62.json}}, "sdr_status": "call_done"}'),
                telegram(64, cfg, M(cfg, "Notes saved for ", "Нотатки збережено для ")
                         + "{{61.properties.firstname}} {{61.properties.lastname}}. "
                         + M(cfg, "Summary, next steps and a recap email come within 15 minutes.",
                             "Підсумок, наступні кроки і лист-підсумок прийдуть протягом 15 хвилин."), chat=chat)],
               [hubspot_search(70, open_deal_filters(cfg), 50, props=DEAL_PROPS, obj="deals", filter=act("pipeline")),
                to_json(71, "{{70.body.results}}"),
                claude(72, pipeline, cfg),
                telegram(73, cfg, claude_text(72), chat=chat)],
               [telegram(50, cfg, help_text, chat=chat,
                         filter=flt("help", ("{{4.action}}", "text:equal", "help")))],
               ),
    ]
    button_route = [
        set_var(80, "action", "{{first(split(1.callback_query.data; :))}}")
        | {"filter": flt("A button pressed in my chat", ("{{1.callback_query.data}}", "exist", None),
                         (cb_chat, "text:equal", my_chat))},
        set_var(79, "cid", "{{last(split(1.callback_query.data; :))}}"),
        get_contact(81, "{{79.cid}}"),
        router(82,
               [patch_contact(83, "{{79.cid}}", '{"sdr_status": "approved"}', filter=cb("approve")),
                telegram(87, cfg, "✅ " + M(cfg, "Approved: ", "Погоджено: ")
                         + "{{81.body.properties.firstname}} {{81.body.properties.lastname}}. "
                         + M(cfg, "It goes out in the next send window.", "Лист піде в найближче робоче вікно."),
                         chat=cb_chat)],
               [patch_contact(88, "{{79.cid}}",
                              '{"sdr_status": "{{ifempty(81.body.properties.sdr_after_send; rejected)}}", '
                              '"sdr_after_send": "", "sdr_draft_email_subject": "", "sdr_draft_email_body": ""}',
                              filter=cb("reject")),
                telegram(89, cfg, "❌ " + M(cfg, "Rejected, nothing will be sent: ", "Відхилено, нічого не буде надіслано: ")
                         + "{{81.body.properties.firstname}} {{81.body.properties.lastname}}.", chat=cb_chat)],
               [to_json(84, "{{81.body.properties}}", filter=cb("redo")),
                claude(85, redo, cfg),
                set_var(86, "redo", claude_text(85)),
                parse_json(90, "{{86.redo}}"),
                patch_contact(91, "{{79.cid}}", "{{86.redo}}"),
                telegram(92, cfg, "✍️ " + M(cfg, "New version for ", "Нова версія для ")
                         + "{{81.body.properties.firstname}} {{81.body.properties.lastname}}:\n\n"
                         "{{90.sdr_draft_email_subject}}\n\n{{90.sdr_draft_email_body}}",
                         chat=cb_chat, buttons="{{79.cid}}")],
               ),
    ]
    return blueprint("Sales 13 - Telegram assistant and one-tap approvals", [
        {"id": 1, "module": "telegram:WatchUpdates", "version": 1, "parameters": {}, "mapper": {},
         "metadata": pos(0)},
        router(99, text_route, button_route),
    ])

def s14_morning_brief(cfg: dict) -> dict:
    prompt = fill_prompt("12-morning-brief.md", base_vars(cfg), {
        "DRAFTS": "{{1.body.total}} {{6.json}}", "CONVERSATIONS": "{{2.body.total}} {{7.json}}",
        "MEETINGS": "{{3.body.total}} {{8.json}}", "STALLED": "{{4.body.total}} {{9.json}}",
        "GDPR": "{{5.body.total}}", "BOUNCES": "{{12.body.total}}",
    })
    days = cfg.get("lifecycle", {}).get("stalled_deal_days", 14)
    short = ["firstname", "lastname", "company", "sdr_status", "sdr_ai_score", "sdr_last_reply_summary",
             "sales_next_meeting"]
    return blueprint("Sales 14 - Morning brief", [
        hubspot_search(1, [{"propertyName": "sdr_status", "operator": "EQ", "value": "draft_ready"}], 15, props=short),
        hubspot_search(2, [{"propertyName": "sdr_status", "operator": "IN",
                            "values": ["in_conversation", "call_done"]}], 15, props=short),
        hubspot_search(3, [{"propertyName": "sales_next_meeting", "operator": "BETWEEN",
                            "value": TODAY_MS, "highValue": day_ms(1)}], 15, props=short),
        hubspot_search(4, open_deal_filters(cfg) + [
            {"propertyName": "hs_lastmodifieddate", "operator": "LT", "value": day_ms(-days)}], 10,
                       props=DEAL_PROPS, obj="deals"),
        hubspot_search(5, [{"propertyName": "sdr_status", "operator": "EQ", "value": "gdpr_request"}], 1,
                       props=["sdr_status"]),
        hubspot_search(12, [{"propertyName": "sdr_status", "operator": "EQ", "value": "bounced"},
                            {"propertyName": "lastmodifieddate", "operator": "GTE", "value": day_ms(-7)}], 1,
                       props=["sdr_status"]),
        to_json(6, "{{1.body.results}}"),
        to_json(7, "{{2.body.results}}"),
        to_json(8, "{{3.body.results}}"),
        to_json(9, "{{4.body.results}}"),
        claude(10, prompt, cfg),
        telegram(11, cfg, claude_text(10)),
    ])


# ================================================================ 9. GROWTH ENGINE

def s10b_winback(cfg: dict) -> dict:
    days = cfg.get("lifecycle", {}).get("lost_recontact_days", 120)
    return blueprint("Sales 10b - Lost deals: schedule a win-back", [
        hubspot_search(1, [
            {"propertyName": "dealstage", "operator": "EQ", "value": cfg["hubspot"].get("deal_stage_lost", "closedlost")},
            {"propertyName": "sales_lost_followup", "operator": "NOT_HAS_PROPERTY"},
        ], 20, props=DEAL_PROPS, obj="deals"),
        iterator(2, "{{1.body.results}}"),
        hubspot_call(3, "GET", "/crm/v4/objects/deals/{{2.id}}/associations/contacts"),
        patch_contact(4, "{{get(get(3.body.results; 1); toObjectId)}}",
                      '{"sales_touch_reason": "winback", "sales_next_touch_date": "%s"}' % day_iso(days),
                      filter=flt("Deal has a contact", ("{{length(3.body.results)}}", "number:greater", "0"))),
        hubspot_call(5, "PATCH", "/crm/v3/objects/deals/{{2.id}}", '{"properties": {"sales_lost_followup": "yes"}}'),
    ])


def s15_buying_committee(cfg: dict, icp: dict) -> dict:
    life = cfg.get("lifecycle", {})
    titles = icp.get("committee_titles") or ["CEO", "COO", "Head of Sales", "CFO"]
    domain = "replace(replace(replace(lower(2.properties.website); /^https?:\\/\\//; emptystring); /^www\\./; emptystring); /\\/.*$/; emptystring)"
    search = json.dumps({"q_organization_domains_list": ["{{12.domain}}"], "person_titles": titles,
                         "include_similar_titles": True, "per_page": 4, "page": 1}, ensure_ascii=False, indent=2)
    create = """{
  "properties": {
    "firstname": {{8.json}},
    "jobtitle": {{9.json}},
    "company": {{10.json}},
    "website": "{{2.properties.website}}",
    "sdr_apollo_id": "{{5.id}}",
    "sdr_lead_source": "committee",
    "sdr_lawful_basis": "%s",
    "sdr_status": "new"
  }
}""" % cfg.get("legal", {}).get("lawful_basis", "legitimate_interest")
    return blueprint("Sales 15 - Buying committee: find colleagues of strong leads", [
        hubspot_search(1, [
            {"propertyName": "sdr_ai_score", "operator": "GTE", "value": str(life.get("committee_min_score", 8))},
            {"propertyName": "sdr_status", "operator": "IN", "values": ["sent", "in_conversation", "meeting_booked"]},
            {"propertyName": "sdr_committee_checked", "operator": "NOT_HAS_PROPERTY"},
        ], life.get("committee_per_day", 5)),
        iterator(2, "{{1.body.results}}"),
        patch_contact(3, "{{2.id}}", '{"sdr_committee_checked": "yes"}'),
        set_var(12, "domain", "{{%s}}" % domain),
        apollo_call(4, "/api/v1/mixed_people/api_search", search,
                    filter=flt("Company website known", ("{{2.properties.website}}", "exist", None))),
        iterator(5, "{{4.body.people}}"),
        hubspot_search(6, [{"propertyName": "sdr_apollo_id", "operator": "EQ", "value": "{{5.id}}"}], 1,
                       props=["sdr_apollo_id"],
                       filter=flt("Not the same person", ("{{5.id}}", "text:notequal", "{{2.properties.sdr_apollo_id}}"))),
        suppression_check(7, "5.id", filter=flt("Not in HubSpot yet", ("{{6.body.total}}", "number:equal", "0"))),
        to_json(8, "{{5.first_name}}", filter=flt("Not on suppression list", NOT_SUPPRESSED(7))),
        to_json(9, "{{5.title}}"),
        to_json(10, "{{ifempty(5.organization.name; 2.properties.company)}}"),
        hubspot_call(11, "POST", "/crm/v3/objects/contacts", create),
    ])


def s16_bounces(cfg: dict) -> dict:
    prompt = fill_prompt("15-bounce-extract.md", {}, {
        "SUBJECT": "{{1.subject}}", "BODY": "{{substring(ifempty(1.text; stripHTML(1.html)); 0; 3000)}}"})
    addr = "{{lower(trim(get(map(2.content; text; type; text); 1)))}}"
    return blueprint("Sales 16 - Deliverability: catch bounced emails", [
        {"id": 1, "module": "google-email:TriggerNewEmail", "version": 2,
         "parameters": {"folder": "INBOX", "searchType": "gmail",
                        "xGmRaw": "from:(mailer-daemon OR postmaster) newer_than:2d",
                        "markSeen": False, "maxResults": 20},
         "mapper": {}, "metadata": pos(1)},
        claude(2, prompt, cfg),
        hubspot_search(3, [{"propertyName": "email", "operator": "EQ", "value": addr}], 1, props=["email", "sdr_status"],
                       filter=flt("An address was found", (addr, "text:contains", "@"))),
        iterator(4, "{{3.body.results}}"),
        patch_contact(5, "{{4.id}}", '{"sdr_status": "bounced", "sdr_next_followup_date": ""}'),
        telegram(6, cfg, M(cfg, "📭 Bounced: {{4.properties.email}}. The contact is excluded from sending. "
                                "More than %d bounces in 7 days pauses sending automatically.",
                           "📭 Відмова доставки: {{4.properties.email}}. Контакт виключено з розсилки. "
                           "Якщо за 7 днів відмов більше %d, відправка стане на паузу автоматично.")
                 % cfg["limits"].get("max_bounces_per_week", 4)),
    ])


def s17_weekly_report(cfg: dict) -> dict:
    week = day_ms(-7)
    sample = ["jobtitle", "company", "sdr_lead_source", "sdr_ai_score", "sdr_ai_offer", "sdr_ai_hook",
              "sdr_draft_email_subject", "sdr_last_reply_summary"]
    count = lambda mid, filters, obj="contacts": hubspot_search(mid, filters, 1, props=["hs_object_id"], obj=obj)  # noqa: E731
    prompt = fill_prompt("14-weekly-report.md", base_vars(cfg), {
        "SENT": "{{1.body.total}}", "POSITIVE": "{{2.body.total}}", "MEETINGS": "{{3.body.total}}",
        "DEALS": "{{4.body.total}}", "WON": "{{5.body.total}}", "NEGATIVE": "{{6.body.total}}",
        "BOUNCES": "{{7.body.total}}", "POSITIVE_SAMPLE": "{{10.json}}", "NEGATIVE_SAMPLE": "{{11.json}}"})
    return blueprint("Sales 17 - Weekly report and what to improve", [
        count(1, [{"propertyName": "sdr_last_sent_date", "operator": "GTE", "value": week}]),
        count(2, [{"propertyName": "sdr_status", "operator": "IN", "values": ["in_conversation", "meeting_booked", "call_done"]},
                  {"propertyName": "lastmodifieddate", "operator": "GTE", "value": week}]),
        count(3, [{"propertyName": "sales_next_meeting", "operator": "GTE", "value": week}]),
        count(4, [{"propertyName": "createdate", "operator": "GTE", "value": week}], obj="deals"),
        count(5, [{"propertyName": "dealstage", "operator": "EQ", "value": cfg["hubspot"]["deal_stage_won"]},
                  {"propertyName": "closedate", "operator": "GTE", "value": week}], obj="deals"),
        count(6, [{"propertyName": "sdr_status", "operator": "IN", "values": ["not_interested", "do_not_contact"]},
                  {"propertyName": "lastmodifieddate", "operator": "GTE", "value": week}]),
        count(7, [{"propertyName": "sdr_status", "operator": "EQ", "value": "bounced"},
                  {"propertyName": "lastmodifieddate", "operator": "GTE", "value": week}]),
        hubspot_search(8, [{"propertyName": "sdr_status", "operator": "IN",
                            "values": ["in_conversation", "meeting_booked", "call_done", "customer"]},
                           {"propertyName": "lastmodifieddate", "operator": "GTE", "value": day_ms(-30)}], 25, props=sample),
        hubspot_search(9, [{"propertyName": "sdr_status", "operator": "IN", "values": ["not_interested", "do_not_contact"]},
                           {"propertyName": "lastmodifieddate", "operator": "GTE", "value": day_ms(-30)}], 25, props=sample),
        to_json(10, "{{8.body.results}}"),
        to_json(11, "{{9.body.results}}"),
        claude(12, prompt, cfg),
        telegram(13, cfg, "📊 " + claude_text(12)),
    ])


# ================================================================ 7. CONNECT ANY OTHER SYSTEM

INTEGRATION_EVENTS = ["lead", "note", "call_notes", "deal", "deal_stage", "status"]
HUB_STATUSES = ["do_not_contact", "customer", "meeting_booked", "gdpr_request", "not_interested", "nurture"]


def integrations(cfg: dict) -> dict:
    return cfg.get("integrations") or {}


def s18_integration_hub(cfg: dict) -> dict:
    """One secured webhook any system can call: website forms, Zapier, n8n, Stripe, your own app."""
    key = str(integrations(cfg).get("inbound_key", ""))
    basis = cfg.get("legal", {}).get("lawful_basis", "legitimate_interest")
    ev = lambda name: ("{{1.event}}", "text:equal", name)  # noqa: E731
    email = "{{lower(trim(1.contact.email))}}"
    create = """{
  "properties": {
    "firstname": {{10.json}},
    "lastname": {{11.json}},
    "email": "%s",
    "phone": "{{1.contact.phone}}",
    "company": {{12.json}},
    "jobtitle": {{13.json}},
    "website": "{{1.contact.website}}",
    "sdr_linkedin_url": "{{1.contact.linkedin_url}}",
    "sdr_sms_consent": "{{ifempty(1.contact.sms_consent; false)}}",
    "sdr_lead_source": "integration",
    "sales_source_detail": {{7.json}},
    "sdr_lawful_basis": "{{ifempty(1.contact.lawful_basis; %s)}}",
    "sdr_status": "new"
  }
}""" % (email, basis)
    note = lambda mid, cid: hubspot_call(mid, "POST", "/crm/v3/objects/notes", json.dumps({  # noqa: E731
        "properties": {"hs_timestamp": "{{formatDate(now; x)}}", "hs_note_body": "@@NOTE@@"},
        "associations": [assoc(cid, 202)]}, indent=2).replace('"@@NOTE@@"', "{{6.json}}"))
    deal = json.dumps({
        "properties": {"dealname": "@@NAME@@", "amount": "{{1.deal.amount}}",
                       "pipeline": cfg["hubspot"]["deal_pipeline_id"],
                       "dealstage": "{{ifempty(1.deal.stage; %s)}}" % cfg["hubspot"]["deal_stage_new"]},
        "associations": [assoc("{{40.id}}", 3)]}, ensure_ascii=False, indent=2).replace('"@@NAME@@"', "{{41.json}}")
    status_re = "^(" + "|".join(HUB_STATUSES) + ")$"
    ok = [
        hubspot_search(5, [{"propertyName": "email", "operator": "EQ", "value": email}], 1,
                       props=["email", "sdr_status", "company"]),
        to_json(6, "{{1.source}}: {{1.text}}"),
        to_json(7, "{{ifempty(1.source; integration)}}"),
        router(8,
               # new lead -> HubSpot (the usual enrich -> draft -> approval flow picks it up)
               [suppression_check(9, "1.contact.email", filter=flt(
                   "New lead, not in HubSpot", ev("lead"), ("{{5.body.total}}", "number:equal", "0"),
                   ("{{1.contact.email}}", "text:contains", "@"))),
                to_json(10, "{{1.contact.first_name}}", filter=flt("Not on suppression list", NOT_SUPPRESSED(9))),
                to_json(11, "{{1.contact.last_name}}"),
                to_json(12, "{{1.contact.company}}"),
                to_json(13, "{{1.contact.title}}"),
                hubspot_call(14, "POST", "/crm/v3/objects/contacts", create, onerror=[ignore(15)]),
                telegram(16, cfg, M(cfg, "🔌 New lead from {{1.source}}: ", "🔌 Новий лід з {{1.source}}: ")
                         + "{{1.contact.first_name}} {{1.contact.last_name}}, {{1.contact.title}}, {{1.contact.company}}\n"
                         + "{{1.text}}\n" + record_link(cfg, "{{14.body.id}}"))],
               # known contact: lead again or a note -> timeline note
               [iterator(20, "{{5.body.results}}", filter=flt(
                   "Note for a known contact", ("{{1.event}}", "text:pattern", "^(lead|note)$"))),
                note(21, "{{20.id}}")],
               # call notes from a dialer or meeting tool -> scenario 07 writes the recap
               [iterator(30, "{{5.body.results}}", filter=flt("Call notes", ev("call_notes"))),
                to_json(31, "{{1.text}}"),
                patch_contact(32, "{{30.id}}", '{"sdr_call_notes": {{31.json}}, "sdr_status": "call_done"}')],
               # new deal (e.g. a signed order form, a paid checkout)
               [iterator(40, "{{5.body.results}}", filter=flt("New deal", ev("deal"))),
                to_json(41, "{{ifempty(1.deal.name; ifempty(40.properties.company; 40.properties.email))}}"),
                hubspot_call(42, "POST", "/crm/v3/objects/deals", deal),
                telegram(43, cfg, M(cfg, "💼 New deal from {{1.source}}: ", "💼 Нова угода з {{1.source}}: ")
                         + "{{1.deal.name}} {{1.deal.amount}}\n" + record_link(cfg, "{{42.body.id}}", "0-3"))],
               # move a deal (e.g. invoice paid -> won)
               [hubspot_call(50, "PATCH", "/crm/v3/objects/deals/{{1.deal.id}}",
                             '{"properties": {"dealstage": "{{1.deal.stage}}"}}',
                             filter=flt("Deal stage change", ev("deal_stage"), ("{{1.deal.id}}", "exist", None),
                                        ("{{1.deal.stage}}", "exist", None)))],
               # status from another system (unsubscribe page, customer portal, booking tool)
               [iterator(60, "{{5.body.results}}", filter=flt(
                   "Allowed status", ev("status"), ("{{1.status}}", "text:pattern", status_re))),
                patch_contact(61, "{{60.id}}", '{"sdr_status": "{{1.status}}"}')],
               # opt-outs from anywhere go to the suppression list too
               [suppression_add(70, "1.contact.email", "opt_out") | {"filter": flt(
                   "Opt-out", ev("status"), ("{{1.status}}", "text:pattern", "^(do_not_contact|gdpr_request)$"),
                   ("{{1.contact.email}}", "text:contains", "@"))}],
               ),
    ]
    respond = lambda mid, status, body: {  # noqa: E731
        "id": mid, "module": "gateway:WebhookRespond", "version": 1, "parameters": {},
        "mapper": {"status": status, "body": body,
                   "headers": [{"key": "Content-Type", "value": "application/json"}]},
        "metadata": pos(mid)}
    return blueprint("Sales 18 - Integration hub: any system in (webhook)", [
        {"id": 1, "module": "gateway:CustomWebHook", "version": 1, "parameters": {"maxResults": 1},
         "mapper": {}, "metadata": pos(0)},
        router(2,
               [respond(3, 401, '{"ok": false, "error": "wrong key"}')
                | {"filter": flt("Wrong or missing key", ("{{1.key}}", "text:notequal", key))}],
               [respond(4, 200, '{"ok": true, "event": "{{1.event}}"}')
                | {"filter": flt("Key is valid", ("{{1.key}}", "text:equal", key),
                                 ("{{1.event}}", "text:pattern", "^(" + "|".join(INTEGRATION_EVENTS) + ")$"))}]
               + ok),
    ])


def s19_email_bridge(cfg: dict, offers: dict) -> dict:
    """Platforms with no API (Contra, Upwork, Fiverr, Malt...): read their notification emails. Never replies."""
    senders = integrations(cfg).get("email_bridge_senders") or []
    prompt = fill_prompt("16-platform-inbox.md", base_vars(cfg, offers), {
        "FROM": "{{1.from.name}} <{{1.from.address}}>", "SUBJECT": "{{1.subject}}",
        "BODY": "{{substring(ifempty(1.text; stripHTML(1.html)); 0; 5000)}}"})
    deal = json.dumps({"properties": {
        "dealname": "@@NAME@@", "pipeline": cfg["hubspot"]["deal_pipeline_id"],
        "dealstage": cfg["hubspot"]["deal_stage_new"], "description": "@@DESC@@"}}, ensure_ascii=False, indent=2)
    deal = deal.replace('"@@NAME@@"', "{{5.json}}").replace('"@@DESC@@"', "{{6.json}}")
    contact = """{
  "properties": {
    "email": "{{lower(trim(4.client_email))}}",
    "firstname": {{7.json}},
    "company": {{8.json}},
    "sdr_lead_source": "platform",
    "sales_source_detail": "{{4.platform}}",
    "sdr_lawful_basis": "contract",
    "sdr_last_reply_summary": {{6.json}},
    "sdr_status": "in_conversation"
  }
}"""
    card = ("{{4.summary}}\n" + M(cfg, "Budget", "Бюджет") + ": {{4.budget}} · "
            + M(cfg, "Deadline", "Дедлайн") + ": {{4.deadline}}\n"
            + M(cfg, "Next step", "Наступний крок") + ": {{4.next_step}}\n\n"
            + M(cfg, "Reply draft (paste it in {{4.platform}}):", "Чернетка відповіді (вставте в {{4.platform}}):")
            + "\n{{4.reply_draft}}\n\n{{4.link}}")
    return blueprint("Sales 19 - Email bridge for platforms without API (Contra, Upwork...)", [
        {"id": 1, "module": "google-email:TriggerNewEmail", "version": 2,
         "parameters": {"folder": "INBOX", "searchType": "gmail",
                        "xGmRaw": "from:(" + " OR ".join(senders) + ") newer_than:2d -from:me",
                        "markSeen": False, "maxResults": 20},
         "mapper": {}, "metadata": pos(1)},
        claude(2, prompt, cfg),
        set_var(3, "platform", claude_text(2)),
        parse_json(4, "{{3.platform}}"),
        to_json(5, "{{4.platform}}: {{ifempty(4.project_title; ifempty(4.client_company; 4.client_name))}}"),
        to_json(6, "{{4.summary}} {{4.budget}} {{4.deadline}} {{4.link}}"),
        to_json(7, "{{4.client_name}}"),
        to_json(8, "{{4.client_company}}"),
        router(9,
               [hubspot_call(10, "POST", "/crm/v3/objects/deals", deal,
                             filter=flt("New inquiry", ("{{4.type}}", "text:equal", "new_inquiry"))),
                telegram(11, cfg, M(cfg, "🧲 New inquiry on {{4.platform}}: ", "🧲 Новий запит на {{4.platform}}: ")
                         + "{{4.project_title}}\n{{4.client_name}} {{4.client_company}}\n" + card + "\n"
                         + record_link(cfg, "{{10.body.id}}", "0-3"))],
               [hubspot_call(12, "POST", "/crm/v3/objects/contacts", contact, onerror=[ignore(13)],
                             filter=flt("New inquiry with an email", ("{{4.type}}", "text:equal", "new_inquiry"),
                                        ("{{4.client_email}}", "text:contains", "@")))],
               [telegram(14, cfg, M(cfg, "💬 New message on {{4.platform}} from ", "💬 Нове повідомлення на {{4.platform}} від ")
                         + "{{4.client_name}}\n" + card,
                         filter=flt("Message in a conversation", ("{{4.type}}", "text:equal", "message")))],
               ),
    ])


def outbound_events(cfg: dict) -> list[str]:
    seen: list[str] = []
    for target in integrations(cfg).get("outbound") or []:
        for e in target.get("events") or []:
            if e not in seen:
                seen.append(e)
    return seen


def s20_outbound(cfg: dict) -> dict:
    """Tell Slack, Teams, Sheets, n8n, Zapier or your backend when a contact reaches a status. Once per status."""
    targets = integrations(cfg).get("outbound") or []
    events = outbound_events(cfg)
    line = ("{{2.properties.sdr_status}}: {{2.properties.firstname}} {{2.properties.lastname}}, "
            "{{2.properties.company}} " + record_link(cfg, "{{2.id}}"))
    routes = []
    for i, t in enumerate(targets):
        mid = 10 + i
        fmt = t.get("format", "json")
        if fmt not in ("json", "slack"):
            sys.exit(f"integrations.outbound[{i}].format must be json or slack")
        if fmt == "slack":
            body = '{"text": {{5.json}}}'
        else:
            body = ('{"event": "status_changed", "status": "{{2.properties.sdr_status}}", "contact_id": "{{2.id}}", '
                    '"hubspot_url": "' + record_link(cfg, "{{2.id}}") + '", "contact": {{4.json}}}')
        routes.append([{
            "id": mid, "module": "http:MakeRequest", "version": 4, "parameters": {"authenticationType": "noAuth"},
            "mapper": {"url": t["url"], "method": "post", "headers": [], "queryParameters": [],
                       "contentType": "json", "inputMethod": "jsonString", "jsonStringBodyContent": body,
                       "parseResponse": False},
            "metadata": pos(mid),
            "filter": flt(str(t.get("name", f"Target {i + 1}")),
                          ("{{2.properties.sdr_status}}", "text:pattern", "^(" + "|".join(t.get("events") or []) + ")$")),
            "onerror": [ignore(30 + i)]}])
    # last route: remember what was sent, so each status goes out once
    routes.append([patch_contact(50, "{{2.id}}", '{"sales_pushed_status": "{{2.properties.sdr_status}}"}')])
    props = ["firstname", "lastname", "email", "phone", "company", "jobtitle", "website", "sdr_status",
             "sdr_lead_source", "sales_source_detail", "sdr_ai_score", "sdr_ai_offer", "sales_pushed_status"]
    return blueprint("Sales 20 - Send events to other systems (Slack, Sheets, any webhook)", [
        hubspot_search(1, [{"propertyName": "lastmodifieddate", "operator": "GTE",
                            "value": "{{formatDate(addHours(now; -2); x)}}"},
                           {"propertyName": "sdr_status", "operator": "IN", "values": events}], 100, props=props),
        iterator(2, "{{1.body.results}}"),
        to_json(4, "{{2.properties}}", filter=flt(
            "Not sent yet", ("{{2.properties.sdr_status}}", "text:notequal", "{{2.properties.sales_pushed_status}}"))),
        to_json(5, line),
        router(6, *routes),
    ])


# ---------------------------------------------------------------- build

SCHEDULES = {
    "00-manual-lead-intake.json": {"type": "immediately"},
    "01-find-leads-apollo.json": {"type": "daily", "time": "sourcing_time"},
    "02-enrich-dossier-drafts.json": {"type": "indefinitely", "interval": 900},
    "03-send-approved.json": {"type": "indefinitely", "interval": 900, "window": True},
    "04-draft-followups.json": {"type": "daily", "time": "followups_time"},
    "05-inbox-replies.json": {"type": "indefinitely", "interval": 900},
    "06-meeting-booked.json": {"type": "immediately"},
    "07-after-call.json": {"type": "indefinitely", "interval": 900},
    "08-stalled-deals.json": {"type": "daily", "time": "brief_time"},
    "09-proposal-draft.json": {"type": "indefinitely", "interval": 900},
    "10-won-onboarding.json": {"type": "indefinitely", "interval": 3600},
    "11-scheduled-touches.json": {"type": "daily", "time": "lifecycle_time"},
    "11b-renewal-radar.json": {"type": "daily", "time": "lifecycle_time"},
    "12-gdpr-erase.json": {"type": "indefinitely", "interval": 3600},
    "12b-retention-review.json": {"type": "weekly", "days": [1], "time": "lifecycle_time"},
    "13-telegram-assistant.json": {"type": "immediately"},
    "14-morning-brief.json": {"type": "daily", "time": "brief_time"},
    "10b-lost-winback.json": {"type": "daily", "time": "lifecycle_time"},
    "15-buying-committee.json": {"type": "daily", "time": "sourcing_time"},
    "16-bounces.json": {"type": "indefinitely", "interval": 900},
    "17-weekly-report.json": {"type": "weekly", "days": [1], "time": "brief_time"},
    "18-integration-hub.json": {"type": "immediately"},
    "19-email-bridge-platforms.json": {"type": "indefinitely", "interval": 900},
    "20-outbound-events.json": {"type": "indefinitely", "interval": 900},
}


# "starter": find leads, first contact, replies, GDPR, assistant, deliverability, weekly report, integrations.
# "full": everything. Scenario 19 and 20 are only built when integrations are configured.
PACKAGES = {
    "starter": ["00", "01", "02", "03", "04", "05", "12-", "12b", "13", "14", "16", "17", "18", "19", "20"],
    "full": None,
}


def in_package(fname: str, package: str) -> bool:
    prefixes = PACKAGES.get(package)
    if package not in PACKAGES:
        sys.exit(f"Unknown package '{package}'. Use one of: {', '.join(PACKAGES)}")
    return prefixes is None or any(fname.startswith(p) for p in prefixes)


def build_all(cfg: dict, icp: dict, offers: dict) -> dict[str, dict]:
    out = {
        "00-manual-lead-intake.json": s0_manual_intake(cfg),
        "01-find-leads-apollo.json": s1_sourcing(cfg, icp),
        "02-enrich-dossier-drafts.json": s2_enrich(cfg, icp, offers),
        "03-send-approved.json": s3_send(cfg),
        "04-draft-followups.json": s4_followups(cfg),
        "05-inbox-replies.json": s5_replies(cfg),
        "06-meeting-booked.json": s6_meeting_booked(cfg, offers),
        "07-after-call.json": s7_after_call(cfg),
        "08-deal-coach.json": s8_deal_coach(cfg, offers),
        "09-proposal-draft.json": s9_proposal(cfg, offers),
        "10-won-onboarding.json": s10_won_onboarding(cfg),
        "11-scheduled-touches.json": s11_touches(cfg),
        "11b-renewal-radar.json": s11b_renewals(cfg),
        "12-gdpr-erase.json": s12_gdpr_erase(cfg),
        "12b-retention-review.json": s12b_retention(cfg),
        "13-telegram-assistant.json": s13_assistant(cfg),
        "14-morning-brief.json": s14_morning_brief(cfg),
        "10b-lost-winback.json": s10b_winback(cfg),
        "15-buying-committee.json": s15_buying_committee(cfg, icp),
        "16-bounces.json": s16_bounces(cfg),
        "17-weekly-report.json": s17_weekly_report(cfg),
        "18-integration-hub.json": s18_integration_hub(cfg),
    }
    if integrations(cfg).get("email_bridge_senders"):
        out["19-email-bridge-platforms.json"] = s19_email_bridge(cfg, offers)
    if outbound_events(cfg):
        out["20-outbound-events.json"] = s20_outbound(cfg)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--example", action="store_true", help="build from *.example.yaml (placeholders allowed)")
    ap.add_argument("--out", help="output folder (default: make/blueprints for --example, "
                                   "else make/blueprints-local, which is git-ignored)")
    args = ap.parse_args()

    cfg = load_yaml("settings", args.example)
    icp = load_yaml("icp", args.example)
    offers = load_yaml("offers", args.example)
    kb_path = ROOT / "config" / ("knowledge.example.yaml" if args.example else "knowledge.yaml")
    KNOWLEDGE.clear()
    if kb_path.exists():
        KNOWLEDGE.update(yaml.safe_load(kb_path.read_text(encoding="utf-8")) or {})
    if not args.example:
        bad = find_placeholders(offers) + find_placeholders(cfg) + unedited_defaults(cfg) + \
            [f"knowledge.{x}" for x in find_placeholders(KNOWLEDGE)]
        if bad:
            sys.exit("Fill in your real values first (these still hold examples or REPLACE): " + ", ".join(bad))

    out = Path(args.out) if args.out else ROOT / "make" / ("blueprints" if args.example else "blueprints-local")
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.json"):
        old.unlink()
    package = "full" if args.example else str(cfg.get("package", "full"))
    built = {k: v for k, v in build_all(cfg, icp, offers).items() if in_package(k, package)}
    for fname, bp in built.items():
        (out / fname).write_text(json.dumps(bp, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    sch = cfg.get("schedule", {})
    schedules = {}
    for fname, s in SCHEDULES.items():
        if fname not in built:
            continue
        entry = {"type": s["type"]}
        for key in ("interval", "days"):
            if key in s:
                entry[key] = s[key]
        if "time" in s:
            entry["time"] = sch.get(s["time"], "09:00")
        if s.get("window"):
            entry["restrict"] = [{"days": sch.get("send_days", [1, 2, 3, 4, 5]),
                                  "time": [sch.get("send_window_start", "09:00"), sch.get("send_window_end", "18:00")]}]
        schedules[fname] = entry
    (out / "schedules.json").write_text(json.dumps(schedules, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(built)} blueprints ({package} package) + schedules.json to {out}")


if __name__ == "__main__":
    main()
