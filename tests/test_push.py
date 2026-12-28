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
    naps = []
    runner.send_telegram(
        "$$ a.com\npaid study",
        opener=lambda url, data, timeout: calls.append((url, data)) or FakeResp(),
        sleep=naps.append,
    )
    url, data = calls[0]
    assert url == "https://api.telegram.org/bot123:abc/sendMessage"
    assert data == b"chat_id=42&text=%24%24+a.com%0Apaid+study"
    assert len(calls) == runner.TG_PINGS == 2
    assert calls[1][1] == b"chat_id=42&text=ping+2%2F2%3A+%24%24+a.com"
    assert naps == [runner.TG_GAP] * 1  # gap between pings, none after the last


def test_telegram_error_never_logs_token(monkeypatch, capsys):
    monkeypatch.setenv("TG_TOKEN", "123:secret")
    monkeypatch.setenv("TG_CHAT", "42")

    def boom(url, **k):
        raise ValueError(f"bad url {url}")

    naps = []
    runner.send_telegram("x", opener=boom, sleep=naps.append)
    out = capsys.readouterr()
    assert naps == [5, 10]  # retries with backoff, then gives up without the repeat ping
    assert "secret" not in out.out + out.err and "ValueError" in out.out + out.err


def test_send_push_hits_ntfy_then_telegram(monkeypatch):
    order = []
    monkeypatch.setattr(runner, "send_ntfy", lambda t, b, p, tg: order.append(("ntfy", t, b, p, tg)))
    monkeypatch.setattr(runner, "send_telegram", lambda text: order.append(("tg", text)))
    runner.send_push("$$ a.com", "paid study", tags="moneybag")
    assert order == [("ntfy", "$$ a.com", "paid study", "max", "moneybag"), ("tg", "$$ a.com\npaid study")]


def test_ntfy_skips_without_topic(monkeypatch):
    monkeypatch.delenv("NTFY_TOPIC", raising=False)
    monkeypatch.setattr(runner.urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no call")))
    runner.send_ntfy("t", "b", "max", "x")


def test_telegram_retries_after_network_blip(monkeypatch):
    monkeypatch.setenv("TG_TOKEN", "123:abc")
    monkeypatch.setenv("TG_CHAT", "42")
    sent = []

    class Ok:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"{}"

    fails = [1]

    def flaky(url, data=None, timeout=None):
        if fails:
            fails.pop()
            raise OSError("blip")
        sent.append(data)
        return Ok()

    naps = []
    runner.send_telegram("hello\nbody", opener=flaky, sleep=naps.append)
    assert len(sent) == 2  # first ping recovered on retry, second ping sent
    assert naps == [5, runner.TG_GAP]
