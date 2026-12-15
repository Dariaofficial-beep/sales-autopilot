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
}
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
    return sorted(Path(tmp).glob("0*.json"))


def test_blueprints_build_and_use_known_modules():
    with tempfile.TemporaryDirectory() as tmp:
        files = build(tmp)
        assert len(files) == 6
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
    for prompt in ("01-dossier-and-drafts.md", "02-follow-up.md"):
        keys = set(re.findall(r'"(sdr_[a-z_]+)"', (ROOT / "prompts" / prompt).read_text()))
        assert keys and keys <= names, f"{prompt} writes unknown properties: {keys - names}"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
