#!/usr/bin/env python3
# Rings the phone (same ntfy topic, max priority) for new inbox mail from a short
# sender list kept in the MAIL_SENDERS secret. Logs are public: never print who or what.
import email
import email.utils
import imaplib
import json
import os
import sys
from email.header import decode_header, make_header
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runner import log, send_push  # noqa: E402

STATE = Path(__file__).resolve().parent / "inbox.json"
CAP = 500


def gmail_query(senders):
    return '"newer_than:2d from:(' + " OR ".join(senders) + ')"'


def pick_new(uids, state):
    # First run only records what is already there, so old mail never rings.
    seen = set(state["uids"]) if state else set()
    new = [u for u in uids if u not in seen] if state else []
    keep = sorted(seen | set(uids), key=int)[-CAP:]
    return new, {"uids": keep}


def header_text(raw):
    msg = email.message_from_bytes(raw)
    subject = str(make_header(decode_header(msg.get("Subject", "")))) or "(no subject)"
    domain = email.utils.parseaddr(msg.get("From", ""))[1].rpartition("@")[2] or "mail"
    return domain, subject


def main(imap_factory=imaplib.IMAP4_SSL):
    senders = [s.strip() for s in os.environ.get("MAIL_SENDERS", "").split(",") if s.strip()]
    user = os.environ.get("EMAIL_FROM", "")
    pw = os.environ.get("EMAIL_APP_PASSWORD", "")
    if not (senders and user and pw):
        log("inbox check skipped: config missing")
        return
    try:
        m = imap_factory("imap.gmail.com", timeout=20)
        m.login(user, pw)
        m.select("INBOX", readonly=True)
        typ, data = m.uid("SEARCH", "X-GM-RAW", gmail_query(senders))
        uids = data[0].decode().split() if typ == "OK" and data and data[0] else []
    except Exception as e:
        log(f"inbox check failed: {type(e).__name__}")  # no message text: it can echo the account
        return
    state = json.loads(STATE.read_text()) if STATE.exists() else None
    new, state = pick_new(uids, state)
    for u in new:
        typ, d = m.uid("FETCH", u, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])")
        if typ == "OK" and d and isinstance(d[0], tuple):
            domain, subject = header_text(d[0][1])
            send_push(f"$$ {domain}", subject, tags="moneybag")
    log(f"inbox: {len(new)} new" if state["uids"] else "inbox: nothing matched")
    STATE.write_text(json.dumps(state))
    try:
        m.logout()
    except Exception:
        pass


if __name__ == "__main__":
    main()
