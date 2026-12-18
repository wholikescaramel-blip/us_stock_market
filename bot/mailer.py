"""Low-level email (Gmail / Google Workspace over IMAP + SMTP with an app password).

Guardrails (agreed with the team):
- Only mail FROM squad_1@ (Karthik) is ever acted on.
- Mail from other squads (squad_N@pg27.mesaschool.co) is read only to send one fixed, polite decline:
  nothing in it is acted on, and the reply never contains any portfolio or client information.
- The inbox is opened read-only, so nothing is marked read, moved or deleted.
- send() refuses any recipient other than squad_1@, except that fixed decline to another squad address.
"""
from __future__ import annotations

import email
import imaplib
import re
import smtplib
from datetime import date, datetime, timezone
from email.message import EmailMessage, Message
from email.header import decode_header, make_header
from email.utils import make_msgid, parseaddr, parsedate_to_datetime

from .config import settings

IMAP_HOST = "imap.gmail.com"
SMTP_HOST = "smtp.gmail.com"


class MailGuardError(RuntimeError):
    pass


SQUAD_DOMAIN = "pg27.mesaschool.co"
SQUAD_RE = re.compile(r"^squad_\d+@pg27\.mesaschool\.co$")


def is_other_squad(addr: str) -> bool:
    """Another team's squad address (not Karthik's): gets a polite decline, never acted on."""
    a = (addr or "").strip().lower()
    return bool(SQUAD_RE.match(a)) and a != settings.report_to


def _domain() -> str:
    return settings.mail_address.split("@")[-1] if "@" in settings.mail_address else "anchorline.local"


def fetch_from(sender: str, since: date) -> list[Message]:
    m = imaplib.IMAP4_SSL(IMAP_HOST)
    try:
        m.login(settings.mail_address, settings.mail_app_password)
        m.select("INBOX", readonly=True)
        typ, data = m.uid("search", None, f'(FROM "{sender}" SINCE {since.strftime("%d-%b-%Y")})')
        if typ != "OK" or not data or not data[0]:
            return []
        out = []
        for uid in data[0].split()[-50:]:  # newest 50 at most per run
            typ, msg_data = m.uid("fetch", uid, "(BODY.PEEK[])")
            if typ == "OK" and msg_data and isinstance(msg_data[0], tuple):
                out.append(email.message_from_bytes(msg_data[0][1]))
        return out
    finally:
        try:
            m.logout()
        except Exception:  # noqa: BLE001
            pass


def send(to: str, subject: str, text: str, html: str | None = None, in_reply_to: str | None = None,
         references: str | None = None, allow_other_squad: bool = False) -> str:
    if to.strip().lower() != settings.report_to and not (allow_other_squad and is_other_squad(to)):
        raise MailGuardError(f"refusing to send to {to}: the bot only writes to {settings.report_to}")
    msg = EmailMessage()
    msg["From"] = f"Anchorline Pilot <{settings.mail_address}>"
    msg["To"] = to
    msg["Subject"] = " ".join(str(subject).split())  # never a line break in a header
    msg_id = make_msgid(domain=_domain())
    msg["Message-ID"] = msg_id
    if in_reply_to:
        # Incoming headers arrive folded across lines; a header we send may not contain a line break.
        in_reply_to = " ".join(str(in_reply_to).split())
        refs = " ".join(f"{references or ''} {in_reply_to}".split()).split(" ")
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = " ".join(dict.fromkeys(refs[-20:]))  # last 20 ids, no repeats
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    with smtplib.SMTP(SMTP_HOST, 587, timeout=30) as s:
        s.starttls()
        s.login(settings.mail_address, settings.mail_app_password)
        s.send_message(msg)
    return msg_id


# ---- parsing helpers ------------------------------------------------------

def subject(msg: Message) -> str:
    """The subject as plain text: encoded words (=?UTF-8?Q?...?=) decoded and folded lines joined.
    A raw folded subject contains line breaks, which a reply's Subject header may not carry."""
    raw = msg.get("Subject") or ""
    try:
        raw = str(make_header(decode_header(raw)))
    except Exception:  # noqa: BLE001  (malformed encoding: fall back to the raw text)
        raw = str(raw)
    return " ".join(raw.split())


def sender_address(msg: Message) -> str:
    return parseaddr(msg.get("From", ""))[1].strip().lower()


def received_at(msg: Message) -> datetime:
    try:
        dt = parsedate_to_datetime(msg.get("Date"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:  # noqa: BLE001
        return datetime.now(timezone.utc)


def auth_failed(msg: Message) -> bool:
    """True only if the receiving server explicitly says the sender failed SPF/DKIM/DMARC.
    (Mail inside the same school domain often carries no such header; that is not a failure.)"""
    res = " ".join(msg.get_all("Authentication-Results", []) or []).lower()
    return bool(re.search(r"\b(dmarc|dkim|spf)=(fail|softfail)\b", res))


def is_automated(msg: Message) -> bool:
    auto = (msg.get("Auto-Submitted") or "no").lower()
    subj = subject(msg).lower()
    return auto != "no" or any(w in subj for w in ("undeliverable", "delivery status", "out of office",
                                                   "automatic reply", "mail delivery"))


def body_text(msg: Message) -> str:
    text = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and "attachment" not in str(part.get("Content-Disposition")):
                text = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
                break
        if not text:
            for part in msg.walk():
                if part.get_content_type() == "text/html":
                    raw = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
                    text = re.sub(r"<[^>]+>", " ", raw)
                    break
    else:
        text = msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", "replace")
    return text.strip()


def new_part(text: str) -> str:
    """Drop the quoted earlier conversation from a reply."""
    lines = []
    for line in text.splitlines():
        if re.match(r"^\s*On .+wrote:\s*$", line) or line.strip().startswith("-----Original Message"):
            break
        if line.lstrip().startswith(">"):
            continue
        lines.append(line)
    return "\n".join(lines).strip()
