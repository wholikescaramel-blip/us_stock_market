from datetime import date

from bot import report


def _facts(**over):
    d = {
        "day": "Wed 16 Dec 2026", "equity": 99_960.0, "cash": 74_227.0, "start": 100_000.0, "last_eq": 100_000.0,
        "since_pct": -0.04, "session_pct": -0.04, "spy_since": -1.58, "spy_session": -1.27, "min_price": 5.0,
        "positions": {}, "completed": 0, "bought": [], "sold": [], "still_open": [], "skipped": [],
        "news": {"read": 100, "ruled_out": 40, "screened": 50, "material": 8},
        "rule_changes": [], "mails": [], "trust": [], "watch": [],
        "runs": {"ok": 90, "failed": 0}, "cost": {"calls": 60, "tokens": 1000, "usd": 0.01},
        "passes": [], "best_miss": None,
    }
    d.update(over)
    return d


def test_quiet_day_says_nothing_was_bought_and_why():
    d = _facts()
    text, html = report.render_text(d), report.render_html(d)
    assert "No new trades since the last report" in text
    assert "WHY NO NEW TRADES" in text and "100 news items read" in text
    assert "Why no new trades" in html and "1.54 points ahead" in html


def test_busy_day_escapes_news_text_and_links():
    trade = {"symbol": "ABC", "qty": 10, "entry_price": 20.0, "reason": "<script>x</script> beat & raise",
             "news_urls": ['https://example.com/a?b=1&c="2"'], "exit_deadline": date(2026, 12, 18)}
    d = _facts(bought=[trade], still_open=[trade],
               positions={"ABC": {"unrealized_plpc": "0.01", "current_price": "20.2"}},
               skipped=[{"symbol": "XYZ", "skip_reason": "score 0.45 below the bar of 0.45", "score": 0.4495,
                         "primary_url": None}],
               passes=[{"grp": "bought", "n": 1, "avg": 1.0, "vs": 0.5, "targets": 0, "stops": 0},
                       {"grp": "ai_skip", "n": 2, "avg": -1.0, "vs": -0.2, "targets": 0, "stops": 1}])
    html = report.render_html(d)
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert 'href="https://example.com/a?b=1&amp;c=&quot;2&quot;"' in html
    assert "0.449 was under the 0.45 bar" in html
    assert "Fri 18 Dec" in html and "What we are learning" in html
    assert "bought 1 stock on fresh company news" in report.render_text(d)


def test_reply_headers_have_no_line_breaks(monkeypatch):
    """Gmail folds References across lines; the reply must still send (bug seen live on 16 Dec)."""
    from bot import mailer
    sent = {}

    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self): pass
        def login(self, *a): pass
        def send_message(self, m): sent["m"] = m

    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    to = mailer.settings.report_to
    mailer.send(to, "Re: a\r\n\tlong subject", "body", in_reply_to="<a@x>\r\n",
                references="<1@x>\r\n\t<2@x> <1@x>")
    m = sent["m"]
    for h in ("Subject", "In-Reply-To", "References"):
        assert "\n" not in m[h] and "\r" not in m[h], h
    assert m["References"] == "<1@x> <2@x> <a@x>"


def test_other_squads_get_only_a_fixed_decline(monkeypatch):
    from email.message import EmailMessage
    from bot import mailer, inbox
    assert mailer.is_other_squad("squad_2@pg27.mesaschool.co")
    assert not mailer.is_other_squad(mailer.settings.report_to)            # Karthik is not "another squad"
    assert not mailer.is_other_squad("squad_2@evil.com")
    assert not mailer.is_other_squad("someone@pg27.mesaschool.co")
    sent = []

    class FakeSMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self): pass
        def login(self, *a): pass
        def send_message(self, m): sent.append(m)

    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)
    import pytest
    with pytest.raises(mailer.MailGuardError):                               # the guard still holds by default
        mailer.send("squad_2@pg27.mesaschool.co", "x", "y")
    with pytest.raises(mailer.MailGuardError):                               # and never opens up to outsiders
        mailer.send("someone@gmail.com", "x", "y", allow_other_squad=True)
    mailer.send("squad_2@pg27.mesaschool.co", "x", "y", allow_other_squad=True)
    assert sent[-1]["To"] == "squad_2@pg27.mesaschool.co"
    m = EmailMessage(); m["From"] = "Rohan Mehta <squad_2@pg27.mesaschool.co>"
    assert inbox._first_name(m) == "Rohan"
    m2 = EmailMessage(); m2["From"] = "squad_3@pg27.mesaschool.co"
    assert inbox._first_name(m2) == "there"
    text = inbox.OTHER_SQUAD_TEXT.format(name="Rohan")
    assert "confidential" in text and "Thank you" in text
