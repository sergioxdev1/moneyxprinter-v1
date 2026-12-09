import io
import json

import logstream


def test_generated_emoji_does_not_abort_on_windows_console(monkeypatch):
    output = io.BytesIO()
    terminal = io.TextIOWrapper(output, encoding="cp1252", write_through=True)
    events = logstream.LogStream()
    message = "Video listo: 🔥 España"

    with monkeypatch.context() as patch:
        patch.setattr(logstream.sys, "stdout", terminal)
        patch.setattr(logstream, "log_stream", events)
        logstream.log(message, "success")

    assert "España" in output.getvalue().decode("cp1252")
    event = next(events.stream())
    assert json.loads(event.removeprefix("data: "))["message"] == message
