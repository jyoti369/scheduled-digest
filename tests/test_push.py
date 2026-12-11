from src.core import runner


class FakeResp:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return b"{}"


def test_telegram_skips_without_secrets(monkeypatch):
    monkeypatch.delenv("TG_TOKEN", raising=False)
    monkeypatch.delenv("TG_CHAT", raising=False)
    runner.send_telegram("x", opener=lambda *a, **k: (_ for _ in ()).throw(AssertionError("no call")))


def test_telegram_posts_chat_and_text(monkeypatch):
    calls = []
    monkeypatch.setenv("TG_TOKEN", "123:abc")
    monkeypatch.setenv("TG_CHAT", "42")
    runner.send_telegram("$$ a.com\npaid study", opener=lambda url, data, timeout: calls.append((url, data)) or FakeResp())
    url, data = calls[0]
    assert url == "https://api.telegram.org/bot123:abc/sendMessage"
    assert data == b"chat_id=42&text=%24%24+a.com%0Apaid+study"


def test_telegram_error_never_logs_token(monkeypatch, capsys):
    monkeypatch.setenv("TG_TOKEN", "123:secret")
    monkeypatch.setenv("TG_CHAT", "42")

    def boom(url, **k):
        raise ValueError(f"bad url {url}")

    runner.send_telegram("x", opener=boom)
    out = capsys.readouterr()
    assert "secret" not in out.out + out.err and "ValueError" in out.out + out.err


def test_send_push_also_goes_to_telegram(monkeypatch):
    sent = []
    monkeypatch.delenv("NTFY_TOPIC", raising=False)
    monkeypatch.setattr(runner, "send_telegram", sent.append)
    runner.send_push("$$ a.com", "paid study")
    assert sent == ["$$ a.com\npaid study"]
