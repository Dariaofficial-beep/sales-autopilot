#!/usr/bin/env python3
"""Setup wizard for beginners.

Answer a few questions; the wizard writes config/*.yaml, builds your Make scenarios
and writes MY-NEXT-STEPS.md with a personal checklist. Run it again any time to change answers.

    python start.py          (or double-click start.bat on Windows, start.command on Mac)
"""
from __future__ import annotations

import getpass
import os
import secrets
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config"

LANG = "en"
T = {
    "welcome": ("Майстер налаштування Sales Autopilot.\nВідповідайте на питання. У [дужках] значення за замовчуванням: натисніть Enter, щоб його залишити.\nКлючі і паролі тут не потрібні: вони вводяться лише в Make.",
                "Sales Autopilot setup wizard.\nAnswer the questions. [Brackets] show the default: press Enter to keep it.\nNo API keys or passwords are needed here: those go only into Make."),
    "need_yaml": ("Потрібна бібліотека PyYAML. Встановити її зараз? (так/ні)", "PyYAML is needed. Install it now? (yes/no)"),
    "no_yaml": ("Без PyYAML продовжити не можна. Виконайте: pip install pyyaml", "Cannot continue without PyYAML. Run: pip install pyyaml"),
    "existing": ("Знайдено ваші попередні відповіді, вони будуть значеннями за замовчуванням.", "Found your previous answers; they are used as defaults."),
    "s_package": ("\n== 1/6. Що запускаємо ==", "\n== 1/6. What to run =="),
    "package": ("1 = Старт: пошук клієнтів, перший лист, відповіді, GDPR, помічник з кнопками погодження, захист від відмов, тижневий звіт, підключення інших систем і платформ (до 15 сценаріїв, радимо почати з нього)\n2 = Повний цикл: ще зустрічі, AI-коуч угод, КП, онбординг, NPS і рекомендації, продовження, команда рішення (до 24 сценаріїв)\nВаш вибір",
                "1 = Starter: find leads, first email, replies, GDPR, assistant with approve buttons, bounce protection, weekly report, connections to other systems and platforms (up to 15 scenarios, recommended to start)\n2 = Full cycle: plus meetings, AI deal coach, proposals, onboarding, NPS and referrals, renewals, buying committee (up to 24 scenarios)\nYour choice"),
    "s_you": ("\n== 2/6. Про вас ==", "\n== 2/6. About you =="),
    "name": ("Ваше ім'я (яким підписувати листи)", "Your name (signature on emails)"),
    "company": ("Назва вашої компанії або бренду", "Your company or brand name"),
    "language": ("Мова листів (наприклад English, Polish, German, Ukrainian)", "Language of the emails (e.g. English, Polish, German, Ukrainian)"),
    "booking": ("Посилання для запису на дзвінок (Calendly тощо), або Enter щоб пропустити", "Meeting booking link (Calendly etc.), or Enter to skip"),
    "s_legal": ("\n== 3/6. Юридичні дані (обов'язкові в ЄС, йдуть у підпис кожного холодного листа) ==",
                "\n== 3/6. Legal details (required in the EU, shown in every cold email) =="),
    "legal_name": ("Повна юридична назва (наприклад «Acme Sp. z o.o.» або «ФОП Іваненко І.І.»)", "Full legal name (e.g. 'Acme Ltd')"),
    "address": ("Юридична адреса", "Registered address"),
    "privacy": ("Посилання на вашу політику конфіденційності (https://...)", "Link to your privacy notice (https://...)"),
    "s_tools": ("\n== 4/6. HubSpot і Telegram ==", "\n== 4/6. HubSpot and Telegram =="),
    "portal": ("HubSpot Account ID (цифри: клік на аватар угорі праворуч у HubSpot)", "HubSpot account ID (digits: click your avatar top right in HubSpot)"),
    "chat": ("Ваш Telegram chat ID (напишіть боту @userinfobot, він покаже число)", "Your Telegram chat ID (message @userinfobot, it replies with a number)"),
    "s_icp": ("\n== 5/6. Кого шукаємо ==", "\n== 5/6. Who to find =="),
    "icp_summary": ("Опишіть ідеального клієнта одним реченням", "Describe your ideal customer in one sentence"),
    "titles": ("Посади через кому (англійською, як в Apollo)", "Job titles, comma separated (as in Apollo)"),
    "countries": ("Країни через кому (англійською)", "Countries, comma separated"),
    "strict": ("Увага: у Німеччині, Польщі та деяких інших країнах холодні B2B-листи зазвичай потребують згоди. Прочитайте docs/compliance.md.",
               "Note: Germany, Poland and some other countries usually require consent even for B2B cold email. Read docs/compliance.md."),
    "sizes": ("Розмір компаній: 1 = 1-10, 2 = 11-50, 3 = 51-200, 4 = 201-1000. Через кому", "Company size: 1 = 1-10, 2 = 11-50, 3 = 51-200, 4 = 201-1000. Comma separated"),
    "keywords": ("Галузі або ключові слова через кому (англійською), або Enter", "Industries or keywords, comma separated, or Enter"),
    "s_offers": ("\n== 6/6. Що ви пропонуєте (1-3 послуги). AI пропонуватиме лише це ==", "\n== 6/6. What you sell (1-3 offers). The AI will only offer these =="),
    "offer_name": ("Послуга {n}: назва (Enter, щоб закінчити)", "Offer {n}: name (Enter to finish)"),
    "offer_for": ("  Для кого", "  Who it is for"),
    "offer_problem": ("  Яку проблему вирішує", "  Problem it solves"),
    "offer_outcome": ("  Який результат отримує клієнт", "  Outcome for the client"),
    "offer_proof": ("  Реальний доказ (кейс, цифра) або Enter. Не вигадуйте: AI цитуватиме це", "  Real proof (case, number) or Enter. Do not invent: the AI will quote it"),
    "offer_price": ("  Ціна або «від ...», або Enter", "  Price or 'from ...', or Enter"),
    "need_offer": ("Потрібна хоча б одна послуга.", "At least one offer is needed."),
    "limit": ("Скільки холодних листів на день надсилати спочатку (радимо 10)", "Cold emails per day to start with (10 recommended)"),
    "s_integr": ("\n== Додатково: підключення інших систем (docs/integrations.uk.md) ==",
                 "\n== Extra: connect other systems (docs/integrations.md) =="),
    "platforms": ("Платформи без API, листи-сповіщення яких читатиме AI (Contra, Upwork...). Домени через кому, або «-» щоб вимкнути",
                  "Platforms without an API whose notification emails the AI reads (Contra, Upwork...). Domains, comma separated, or '-' to turn off"),
    "slack": ("Посилання Incoming Webhook зі Slack або Teams для сповіщень команди, або Enter щоб пропустити",
              "Slack or Teams incoming webhook URL for team alerts, or Enter to skip"),
    "key_made": ("Секретний ключ для інтеграційного хабу (сценарій 18) створено і збережено в config/settings.yaml.",
                 "A secret key for the integration hub (scenario 18) was generated and saved in config/settings.yaml."),
    "saved": ("\nЗбережено: config/settings.yaml, config/icp.yaml, config/offers.yaml", "\nSaved: config/settings.yaml, config/icp.yaml, config/offers.yaml"),
    "building": ("Збираю сценарії Make...", "Building your Make scenarios..."),
    "built": ("Готово: файли для імпорту лежать у make/blueprints-local/", "Done: files to import are in make/blueprints-local/"),
    "hubspot_now": ("Створити поля в HubSpot зараз? Потрібен токен Private App (див. MY-NEXT-STEPS.md, крок 2). (так/ні)",
                    "Create the HubSpot fields now? You need a Private App token (see MY-NEXT-STEPS.md, step 2). (yes/no)"),
    "token": ("Вставте токен (він не зберігається і не показується на екрані): ", "Paste the token (not stored, not shown): "),
    "finish": ("\nВсе. Далі відкрийте файл MY-NEXT-STEPS.md: там ваш покроковий план.", "\nAll set. Now open MY-NEXT-STEPS.md: it is your step-by-step plan."),
    "invalid": ("Некоректне значення, спробуйте ще раз.", "That does not look right, try again."),
    "required": ("Це поле обов'язкове.", "This field is required."),
}
YES = {"y", "yes", "т", "так", "д", "да", "1"}


def t(key: str, **kw) -> str:
    uk, en = T[key]
    return (uk if LANG == "uk" else en).format(**kw)


def ask(key: str, default: str = "", required: bool = True, check=None, **kw) -> str:
    prompt = t(key, **kw)
    while True:
        suffix = f" [{default}]" if default else ""
        value = input(f"{prompt}{suffix}: ").strip() or default
        if not value and required:
            print(t("required"))
            continue
        if value and check and not check(value):
            print(t("invalid"))
            continue
        return value


def yes(key: str) -> bool:
    return input(t(key) + " ").strip().lower() in YES


def csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def ensure_yaml():
    try:
        import yaml  # noqa: F401
        return
    except ImportError:
        pass
    if yes("need_yaml"):
        subprocess.run([sys.executable, "-m", "pip", "install", "--user", "pyyaml"], check=False)
    try:
        import yaml  # noqa: F401
    except ImportError:
        sys.exit(t("no_yaml"))


def load(name: str, yaml) -> tuple[dict, bool]:
    mine = CONFIG / f"{name}.yaml"
    if mine.exists():
        return yaml.safe_load(mine.read_text(encoding="utf-8")) or {}, True
    return yaml.safe_load((CONFIG / f"{name}.example.yaml").read_text(encoding="utf-8")) or {}, False


SIZES = {"1": "1,10", "2": "11,50", "3": "51,200", "4": "201,1000"}
STRICT = {"germany", "poland", "deutschland", "polska"}


def main() -> None:
    global LANG
    choice = input("Мова / Language: 1 = Українська, 2 = English [1]: ").strip() or "1"
    LANG = "en" if choice == "2" else "uk"
    print(t("welcome"))
    ensure_yaml()
    import yaml

    settings, had = load("settings", yaml)
    icp, _ = load("icp", yaml)
    offers_cfg, _ = load("offers", yaml)
    if had:
        print(t("existing"))
    # example identity values must never become defaults
    def mine(value, example_values):
        return "" if (not had or str(value) in example_values) else str(value)

    print(t("s_package"))
    pk = ask("package", "2" if settings.get("package") == "full" and had else "1", check=lambda v: v in {"1", "2"})
    settings["package"] = "full" if pk == "2" else "starter"
    settings["ui_language"] = LANG

    print(t("s_you"))
    s = settings.setdefault("sender", {})
    s["name"] = ask("name", mine(s.get("name"), {"Alex"}))
    s["company"] = ask("company", mine(s.get("company"), {"Acme Automation"}))
    s["language"] = ask("language", s.get("language", "English"))
    s["booking_url"] = ask("booking", mine(s.get("booking_url"), {"https://calendly.com/your-name/30min"}),
                           required=False, check=lambda v: v.startswith("http"))

    print(t("s_legal"))
    lg = settings.setdefault("legal", {})
    lg["legal_name"] = ask("legal_name", mine(lg.get("legal_name"), {"Acme Automation GmbH"}))
    lg["address"] = ask("address", mine(lg.get("address"), {"Example Street 1, 10115 Berlin, Germany"}))
    lg["privacy_notice_url"] = ask("privacy", mine(lg.get("privacy_notice_url"), {"https://example.com/privacy"}),
                                   check=lambda v: v.startswith("http"))

    print(t("s_tools"))
    settings.setdefault("hubspot", {})["portal_id"] = ask(
        "portal", mine(settings["hubspot"].get("portal_id"), {"00000000"}), check=lambda v: v.isdigit())
    settings.setdefault("telegram", {})["chat_id"] = ask(
        "chat", mine(settings["telegram"].get("chat_id"), {"000000000"}), check=lambda v: re.fullmatch(r"-?\d+", v))

    print(t("s_icp"))
    a = icp.setdefault("apollo_search", {})
    icp["summary"] = ask("icp_summary", str(icp.get("summary", "")).strip())
    a["person_titles"] = csv(ask("titles", ", ".join(a.get("person_titles", []))))
    a["person_locations"] = csv(ask("countries", ", ".join(a.get("person_locations", []))))
    if STRICT & {c.lower() for c in a["person_locations"]}:
        print(t("strict"))
    reverse = {v: k for k, v in SIZES.items()}
    current = ",".join(reverse.get(r, "") for r in a.get("organization_num_employees_ranges", [])).strip(",")
    sizes = ask("sizes", current or "2,3", check=lambda v: all(x in SIZES for x in csv(v)))
    a["organization_num_employees_ranges"] = [SIZES[x] for x in csv(sizes)]
    kw = ask("keywords", ", ".join(a.get("q_organization_keyword_tags", [])), required=False)
    if kw:
        a["q_organization_keyword_tags"] = csv(kw)
    else:
        a.pop("q_organization_keyword_tags", None)
    a.pop("person_seniorities", None)  # titles are enough and easier to understand
    a["include_similar_titles"] = True

    print(t("s_offers"))
    old = offers_cfg.get("offers", []) if had else []
    offers = []
    for n in range(1, 4):
        prev = old[n - 1] if n - 1 < len(old) else {}
        name = ask("offer_name", prev.get("name", ""), required=(n == 1), n=n)
        if not name:
            break
        o = {"name": name}
        for key, field in (("offer_for", "for"), ("offer_problem", "problem"), ("offer_outcome", "outcome")):
            o[field] = ask(key, prev.get(field, ""))
        for key, field in (("offer_proof", "proof"), ("offer_price", "pricing")):
            v = ask(key, "" if str(prev.get(field, "")).upper().startswith("REPLACE") else prev.get(field, ""),
                    required=False)
            if v:
                o[field] = v
        offers.append(o)
    offers_cfg["offers"] = offers

    lim = settings.setdefault("limits", {})
    lim["emails_per_day"] = int(ask("limit", str(lim.get("emails_per_day", 10) if had else 10),
                                    check=lambda v: v.isdigit() and 1 <= int(v) <= 50))

    print(t("s_integr"))
    integ = settings.setdefault("integrations", {})
    if len(str(integ.get("inbound_key", ""))) < 20 or str(integ.get("inbound_key", "")).startswith("change-me"):
        integ["inbound_key"] = secrets.token_urlsafe(24)
        print(t("key_made"))
    plat = ask("platforms", ", ".join(integ.get("email_bridge_senders") or []) or "-", required=False)
    integ["email_bridge_senders"] = [] if plat.strip() == "-" else csv(plat)
    old = [o for o in integ.get("outbound") or [] if "REPLACE" not in str(o.get("url", "")).upper()]
    slack_old = next((o["url"] for o in old if o.get("format") == "slack"), "")
    slack = ask("slack", slack_old, required=False, check=lambda v: v.startswith("https://"))
    old = [o for o in old if o.get("format") != "slack"]
    if slack:
        old.insert(0, {"name": "Team chat", "url": slack, "format": "slack",
                       "events": ["meeting_booked", "customer", "gdpr_request"]})
    integ["outbound"] = old

    for name, data in (("settings", settings), ("icp", icp), ("offers", offers_cfg)):
        (CONFIG / f"{name}.yaml").write_text(
            "# Written by start.py. You can edit it by hand or run start.py again.\n"
            + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")
    print(t("saved"))

    print(t("building"))
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "build_blueprints.py")])
    if r.returncode != 0:
        sys.exit(1)
    print(t("built"))
    files = sorted(p.name for p in (ROOT / "make" / "blueprints-local").glob("*.json") if p.name != "schedules.json")
    write_next_steps(settings, files)

    if yes("hubspot_now"):
        token = getpass.getpass(t("token"))
        if token:
            subprocess.run([sys.executable, str(ROOT / "tools" / "setup_hubspot.py"), "--lang", LANG],
                           env={**os.environ, "HUBSPOT_TOKEN": token})
    print(t("finish"))


def write_next_steps(settings: dict, files: list[str]) -> None:
    full = settings.get("package") == "full"
    sch = settings.get("schedule", {})
    if LANG == "uk":
        lines = [
            "# Мій план запуску",
            "",
            "Цей файл створив start.py лише для вас, у git він не потрапляє. Відмічайте пункти по ходу.",
            "",
            "## 1. Пошта для розсилки (почніть сьогодні, прогрів 2 тижні)",
            "- [ ] Купити окремий домен, схожий на ваш (наприклад get-вашбренд.com). З основного домену холодні листи не надсилаємо.",
            "- [ ] Створити на ньому скриньку Google Workspace.",
            "- [ ] Налаштувати SPF, DKIM і DMARC (docs/setup.uk.md, розділ 1).",
            "- [ ] 2 тижні листуватися з цієї скриньки вручну. Сценарій 03 до того не вмикати.",
            "",
            "## 2. HubSpot",
            "- [ ] Settings > Integrations > Private Apps > Create a private app. Дозволи (scopes): crm.schemas.contacts.read/write, crm.schemas.deals.read/write.",
            "- [ ] Скопіювати токен і запустити `python start.py` ще раз (на останнє питання відповісти «так»), або: `HUBSPOT_TOKEN=токен python tools/setup_hubspot.py --lang uk`.",
            "- [ ] Contacts > будь-який контакт > Customize > додати групу полів **SDR Autopilot**.",
            "- [ ] Створити збережений фільтр контактів «На перевірку»: Статус = «Чернетка готова».",
            "",
            "## 3. Telegram",
            "- [ ] У @BotFather створити бота (/newbot), зберегти токен.",
            "- [ ] Написати своєму боту будь-яке повідомлення, щоб він міг вам відповідати.",
            "",
            "## 4. Make.com",
            "- [ ] Connections > Add: HubSpot CRM, Apollo (master API key), Anthropic Claude (ключ з console.anthropic.com), Gmail (скринька для розсилки), Telegram Bot (токен бота).",
            "- [ ] Data stores > Add: назва `suppression`, поля `reason` (text) і `date` (text).",
            "- [ ] Для кожного файлу нижче: Scenarios > Create > ... > Import Blueprint, клікнути модулі з червоним значком і обрати свої підключення, натиснути Run once.",
            "",
        ]
        lines += [f"  - [ ] `make/blueprints-local/{f}`" for f in files]
        lines += [
            "",
            "- [ ] Розклад кожного сценарію взяти з `make/blueprints-local/schedules.json`.",
            "",
            "## 5. Вмикаємо по черзі",
            f"- [ ] 01 (пошук, щодня о {sch.get('sourcing_time', '08:00')}) і 02 (досьє). Переглянути 5-10 перших чернеток у HubSpot.",
            "- [ ] 05 (відповіді), 12 і 12b (GDPR), 13 (Telegram-помічник і кнопки погодження), 14 (ранковий бриф), 16 (відмови доставки), 17 (тижневий звіт).",
            "- [ ] За бажанням: скопіюйте config/knowledge.example.yaml у config/knowledge.yaml, впишіть FAQ, відповіді на заперечення і кейси, запустіть майстер ще раз. Відповіді AI стануть значно точнішими.",
            "- [ ] Після прогріву пошти: 03 (відправка) і 04 (фоллоу-апи).",
            "- [ ] Інші системи: 18 (вхідний хаб: сайт, Zapier, n8n, Stripe...), 19 (Contra, Upwork та інші платформи через листи), 20 (сповіщення в Slack, Teams, Sheets). Рецепти: docs/integrations.uk.md. Ваш секретний ключ хабу лежить у config/settings.yaml (integrations.inbound_key), нікому його не показуйте.",
        ]
        if full:
            lines += ["- [ ] Повний цикл: 06 (Calendly, docs/setup.uk.md), 07, 08, 09, 10, 10b, 11, 11b, 15."]
        lines += [
            "",
            "## Щодня",
            "1. Зранку читаєте бриф у Telegram.",
            "2. Під кожною чернеткою в Telegram є кнопки: ✅ Погодити, ❌ Відхилити, ✍️ Переписати, HubSpot (щоб відредагувати вручну).",
            "3. Система сама надсилає лист у робочий час і веде історію в HubSpot.",
            "",
            "Питання і відповіді: docs/beginner-guide.uk.md",
        ]
    else:
        lines = [
            "# My launch plan",
            "",
            "Written by start.py just for you; it is not committed to git. Tick items as you go.",
            "",
            "## 1. Sending mailbox (start today, 2 weeks of warm-up)",
            "- [ ] Buy a separate domain similar to yours (e.g. get-yourbrand.com). Never send cold email from your main domain.",
            "- [ ] Create a Google Workspace mailbox on it.",
            "- [ ] Set up SPF, DKIM and DMARC (docs/setup.md, section 1).",
            "- [ ] Use the mailbox by hand for 2 weeks. Keep scenario 03 off until then.",
            "",
            "## 2. HubSpot",
            "- [ ] Settings > Integrations > Private Apps > Create a private app. Scopes: crm.schemas.contacts.read/write, crm.schemas.deals.read/write.",
            "- [ ] Copy the token and run `python start.py` again (answer yes to the last question), or: `HUBSPOT_TOKEN=token python tools/setup_hubspot.py`.",
            "- [ ] Contacts > any contact > Customize > add the **SDR Autopilot** property group.",
            "- [ ] Save a contact view 'To review': SDR status = Draft ready.",
            "",
            "## 3. Telegram",
            "- [ ] Create a bot with @BotFather (/newbot), keep the token.",
            "- [ ] Send your bot any message so it can write to you.",
            "",
            "## 4. Make.com",
            "- [ ] Connections > Add: HubSpot CRM, Apollo (master API key), Anthropic Claude (key from console.anthropic.com), Gmail (the sending mailbox), Telegram Bot (bot token).",
            "- [ ] Data stores > Add: name `suppression`, fields `reason` (text) and `date` (text).",
            "- [ ] For each file below: Scenarios > Create > ... > Import Blueprint, click modules with a red badge and pick your connections, press Run once.",
            "",
        ]
        lines += [f"  - [ ] `make/blueprints-local/{f}`" for f in files]
        lines += [
            "",
            "- [ ] Take each scenario's schedule from `make/blueprints-local/schedules.json`.",
            "",
            "## 5. Turn on step by step",
            f"- [ ] 01 (search, daily at {sch.get('sourcing_time', '08:00')}) and 02 (dossiers). Review the first 5-10 drafts in HubSpot.",
            "- [ ] 05 (replies), 12 and 12b (GDPR), 13 (assistant and approve buttons), 14 (morning brief), 16 (bounces), 17 (weekly report).",
            "- [ ] Optional: copy config/knowledge.example.yaml to config/knowledge.yaml, add your FAQ, objection answers and cases, run the wizard again. AI answers get much more precise.",
            "- [ ] After the mailbox warm-up: 03 (sending) and 04 (follow-ups).",
            "- [ ] Other systems: 18 (inbound hub: website, Zapier, n8n, Stripe...), 19 (Contra, Upwork and other platforms via their emails), 20 (alerts to Slack, Teams, Sheets). Recipes: docs/integrations.md. Your hub secret key is in config/settings.yaml (integrations.inbound_key); keep it private.",
        ]
        if full:
            lines += ["- [ ] Full cycle: 06 (Calendly, see docs/setup.md), 07, 08, 09, 10, 10b, 11, 11b, 15."]
        lines += [
            "",
            "## Every day",
            "1. Read the morning brief in Telegram.",
            "2. Every draft in Telegram has buttons: ✅ Approve, ❌ Reject, ✍️ Rewrite, HubSpot (to edit by hand).",
            "3. The system sends it during working hours and logs everything in HubSpot.",
            "",
            "Questions and answers: docs/beginner-guide.md",
        ]
    (ROOT / "MY-NEXT-STEPS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print()
        sys.exit(1)
