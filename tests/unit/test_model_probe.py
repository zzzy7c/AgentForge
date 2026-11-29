import json

import httpx
import pytest

from scripts.probe_model import classify_error, probe


@pytest.mark.parametrize(
    "status, category",
    [
        (503, "service_unavailable"),
        (401, "authentication"),
        (403, "authentication"),
        (429, "rate_limit"),
    ],
)
def test_http_error(status: int, category: str) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, text="secret-credential", request=request)

    with httpx.Client(transport=httpx.MockTransport(respond), base_url="https://fake/") as c:
        with pytest.raises(httpx.HTTPStatusError) as caught:
            probe(c, "fake")
        assert classify_error(caught.value) == category
        assert "secret" not in classify_error(caught.value)


def test_timeout() -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("secret-credential", request=request)

    with httpx.Client(transport=httpx.MockTransport(respond), base_url="https://fake/") as c:
        with pytest.raises(httpx.ReadTimeout) as caught:
            probe(c, "fake")
        assert classify_error(caught.value) == "timeout"


def test_simulated_protocol() -> None:
    calls = 0

    def respond(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        body = json.loads(request.content)
        message: dict[str, object]
        if calls == 1:
            assert body["response_format"]["type"] == "json_schema"
            message = {"role": "assistant", "content": '{"ok":true}'}
        elif calls == 2:
            message = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "stage0_echo", "arguments": '{"ok":true}'},
                    }
                ],
            }
        else:
            assert body["messages"][-1]["tool_call_id"] == "call_1"
            message = {"role": "assistant", "content": "done"}
        return httpx.Response(200, json={"choices": [{"message": message}]})

    with httpx.Client(transport=httpx.MockTransport(respond), base_url="https://fake/") as c:
        assert probe(c, "fake")["tool_round_trip"] == "passed"
    assert calls == 3
