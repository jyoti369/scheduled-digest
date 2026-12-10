from src.core import inbox


def test_first_run_records_but_does_not_ring():
    new, state = inbox.pick_new(["5", "7"], None)
    assert new == [] and state == {"uids": ["5", "7"]}


def test_only_unseen_ring():
    new, state = inbox.pick_new(["5", "7", "9"], {"uids": ["5", "7"]})
    assert new == ["9"] and state["uids"] == ["5", "7", "9"]


def test_cap_keeps_newest():
    old = {"uids": [str(i) for i in range(inbox.CAP)]}
    _, state = inbox.pick_new([str(inbox.CAP)], old)
    assert len(state["uids"]) == inbox.CAP and state["uids"][-1] == str(inbox.CAP)


def test_header_text():
    raw = b"From: Panel <noreply@example.com>\r\nSubject: =?utf-8?q?New_test_=E2=9C=93?=\r\n\r\n"
    assert inbox.header_text(raw) == ("example.com", "New test ✓")


def test_query_quotes_and_ors():
    assert inbox.gmail_query(["a.com", "b.io"]) == '"newer_than:2d from:(a.com OR b.io)"'


class FakeImap:
    def __init__(self, *a, **k):
        pass

    def login(self, u, p):
        pass

    def select(self, *a, **k):
        pass

    def uid(self, cmd, *args):
        if cmd == "SEARCH":
            return "OK", [b"11 12"]
        return "OK", [(b"x", b"From: a@example.com\r\nSubject: paid study\r\n\r\n")]

    def logout(self):
        pass


def test_main_rings_new_mail(tmp_path, monkeypatch):
    pushed = []
    monkeypatch.setattr(inbox, "STATE", tmp_path / "inbox.json")
    monkeypatch.setattr(inbox, "send_push", lambda t, b, **k: pushed.append((t, b)))
    monkeypatch.setenv("MAIL_SENDERS", "example.com")
    monkeypatch.setenv("EMAIL_FROM", "u")
    monkeypatch.setenv("EMAIL_APP_PASSWORD", "p")
    (tmp_path / "inbox.json").write_text('{"uids": ["11"]}')
    inbox.main(imap_factory=FakeImap)
    assert pushed == [("$$ example.com", "paid study")]
    inbox.main(imap_factory=FakeImap)  # same mail again: no second ring
    assert len(pushed) == 1


def test_main_skips_without_config(monkeypatch):
    monkeypatch.delenv("MAIL_SENDERS", raising=False)
    inbox.main(imap_factory=lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not connect")))
