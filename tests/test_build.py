"""Run with:  python -m pytest -q   (or just: python tests/test_build.py)"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Every module the blueprints may use. All were checked against Make's catalog (eu1, Dec 2026).
KNOWN_MODULES = {
    "gateway:CustomWebHook", "gateway:WebhookRespond", "hubspotcrm:MakeAPICall", "apollo:makeApiCall",
    "builtin:BasicFeeder", "builtin:Ignore", "builtin:Resume", "http:MakeRequest", "json:TransformToJSON",
    "json:ParseJSON", "anthropic-claude:createAMessage", "util:SetVariable2", "util:FunctionSleep",
    "telegram:SendReplyMessage", "google-email:ActionSendEmail", "google-email:TriggerNewEmail", "twilio:SendSMS",
    "builtin:BasicRouter", "util:TextAggregator", "telegram:WatchUpdates", "datastore:ExistRecord",
    "datastore:AddRecord",
}


EXPECTED_SCENARIOS = 24
SECRET_PATTERNS = [r"pat-[a-z0-9]{2}-[0-9a-f-]{20,}", r"sk-ant-[A-Za-z0-9_-]{10,}", r"AC[0-9a-f]{32}",
                   r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b", r"__IMTCONN__\"?:\s*\d"]


def walk(flow):
    for m in flow:
        yield m
        yield from walk(m.get("onerror", []))
        for r in m.get("routes", []):
            yield from walk(r.get("flow", []))


def build(tmp):
    subprocess.run([sys.executable, str(ROOT / "tools" / "build_blueprints.py"), "--example", "--out", tmp],
                   check=True, capture_output=True)
    return sorted(f for f in Path(tmp).glob("*.json") if f.name != "schedules.json")


def body_as_json(body):
    """Replace every {{mapping}} with a placeholder and parse the result: HubSpot bodies must stay valid JSON."""
    body = re.sub(r"\{\{.*?\}\}", "\x00", body, flags=re.S)
    out, in_str = [], False
    for i, ch in enumerate(body):
        if ch == '"' and (i == 0 or body[i - 1] != "\\"):
            in_str = not in_str
        out.append(("X" if in_str else '"X"') if ch == "\x00" else ch)
    return json.loads("".join(out))


def test_blueprints_build_and_use_known_modules():
    with tempfile.TemporaryDirectory() as tmp:
        files = build(tmp)
        assert len(files) == EXPECTED_SCENARIOS
        for f in files:
            bp = json.loads(f.read_text())
            ids = [m["id"] for m in walk(bp["flow"])]
            assert len(ids) == len(set(ids)), f"duplicate module ids in {f.name}"
            for m in walk(bp["flow"]):
                assert m["module"] in KNOWN_MODULES, f"{f.name}: unknown module {m['module']}"
            text = f.read_text()
            for chunk in text.split("{{")[1:]:
                assert "}}" in chunk, f"unclosed {{{{ mapping in {f.name}"
            assert not re.search(r"\[\[[A-Z_]+\]\]|<<[A-Z_]+>>", text), f"unfilled prompt placeholder in {f.name}"
            for m in walk(bp["flow"]):
                body = (m.get("mapper") or {}).get("body")
                if body and m["module"] == "hubspotcrm:MakeAPICall":
                    body_as_json(body)  # raises if a body is not valid JSON


def test_only_one_scenario_sends_email():
    """The human-approval rule: only scenario 03 sends, and only contacts with sdr_status = approved."""
    with tempfile.TemporaryDirectory() as tmp:
        for f in build(tmp):
            bp = json.loads(f.read_text())
            senders = [m for m in walk(bp["flow"]) if m["module"] in {"google-email:ActionSendEmail", "twilio:SendSMS"}]
            if f.name.startswith("03-"):
                assert senders and '\\"value\\": \\"approved\\"' in f.read_text()
            else:
                assert not senders, f"{f.name} must not send messages"


def test_committed_blueprints_match_generator():
    with tempfile.TemporaryDirectory() as tmp:
        build(tmp)
        for f in sorted((ROOT / "make" / "blueprints").glob("*.json")):
            assert f.read_text() == (Path(tmp) / f.name).read_text(), f"{f.name} is stale: run build_blueprints.py --example"


def test_no_secrets_in_repo():
    for f in ROOT.rglob("*"):
        if f.is_file() and ".git" not in f.parts and f.suffix in {".json", ".yaml", ".yml", ".md", ".py", ".txt"}:
            text = f.read_text(errors="ignore")
            for pat in SECRET_PATTERNS:
                assert not re.search(pat, text), f"possible secret ({pat}) in {f.relative_to(ROOT)}"


def test_hubspot_properties_cover_prompt_fields():
    spec = json.loads((ROOT / "hubspot" / "properties.json").read_text())
    names = {p["name"] for p in spec["contact_properties"]}
    for prompt in ("01-dossier-and-drafts.md", "02-follow-up.md", "05-after-call.md", "07-onboarding-welcome.md",
                   "08-scheduled-touch.md", "11-assistant-draft.md"):
        keys = set(re.findall(r'"(sdr_[a-z_]+)"', (ROOT / "prompts" / prompt).read_text()))
        assert keys and keys <= names, f"{prompt} writes unknown properties: {keys - names}"


WIZARD_ANSWERS = "\n".join([
    "{lang}", "1", "Alex", "TestCo", "English", "", "TestCo Ltd", "1 Test Street, Dublin",
    "https://testco.example/privacy", "12345678", "987654321", "", "", "Ireland", "", "",
    "Lead bot", "agencies", "slow replies", "replies in 1 minute", "", "", "", "", "contra.com, upwork.com", "", "no",
]) + "\n"


def test_wizard_builds_starter_package_in_both_languages():
    for lang, word in (("1", "Чернетка"), ("2", "Draft ready")):
        with tempfile.TemporaryDirectory() as tmp:
            for f in ROOT.rglob("*"):
                rel = f.relative_to(ROOT)
                if f.is_file() and ".git" not in rel.parts and "blueprints-local" not in rel.parts \
                        and rel.parts[0] != "config" or (f.is_file() and f.name.endswith(".example.yaml")):
                    (Path(tmp) / rel).parent.mkdir(parents=True, exist_ok=True)
                    (Path(tmp) / rel).write_bytes(f.read_bytes())
            r = subprocess.run([sys.executable, str(Path(tmp) / "start.py")], input=WIZARD_ANSWERS.format(lang=lang),
                               capture_output=True, text=True, cwd=tmp)
            assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
            built = [f for f in (Path(tmp) / "make" / "blueprints-local").glob("*.json") if f.name != "schedules.json"]
            assert len(built) == 14  # starter + hub + email bridge (no outbound target given)
            settings_text = (Path(tmp) / "config" / "settings.yaml").read_text()
            assert "change-me" not in settings_text and "contra.com" in settings_text
            assert word in (Path(tmp) / "make" / "blueprints-local" / "02-enrich-dossier-drafts.json").read_text()
            assert (Path(tmp) / "MY-NEXT-STEPS.md").exists()


def test_ukrainian_labels_cover_every_field():
    spec = json.loads((ROOT / "hubspot" / "properties.json").read_text())
    uk = json.loads((ROOT / "hubspot" / "labels.uk.json").read_text())
    for p in spec["contact_properties"] + spec["deal_properties"]:
        assert p["name"] in uk["properties"], f"no Ukrainian label for {p['name']}"
        for o in p.get("options", []):
            assert o["value"] in uk["options"].get(p["name"], {}), f"no Ukrainian label for {p['name']}={o['value']}"


def test_docs_exist_in_both_languages():
    for en in ["README.md", "CONTRIBUTING.md", *[f"docs/{f.name}" for f in (ROOT / "docs").glob("*.md")
                                                 if not f.name.endswith(".uk.md")]]:
        uk = ROOT / en.replace(".md", ".uk.md")
        assert uk.exists(), f"missing Ukrainian version of {en}"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
