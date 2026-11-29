"""Stage 0 protocol probe only; no workflow or production provider implementation."""

import json
import os
from typing import Any

import httpx


def classify_error(error: Exception) -> str:
    if isinstance(error, httpx.TimeoutException):
        return "timeout"
    if isinstance(error, httpx.HTTPStatusError):
        status = error.response.status_code
        if status in (401, 403):
            return "authentication"
        if status == 429:
            return "rate_limit"
        if status >= 500:
            return "service_unavailable"
        return "request_rejected"
    if isinstance(error, httpx.TransportError):
        return "transport"
    return "invalid_response"


def probe(client: httpx.Client, model: str) -> dict[str, Any]:
    schema = {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}},
        "required": ["ok"],
        "additionalProperties": False,
    }
    response = client.post(
        "chat/completions",
        json={
            "model": model,
            "messages": [
                {"role": "user", "content": "Return ok=true in the required JSON schema."}
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "probe", "strict": True, "schema": schema},
            },
        },
    )
    response.raise_for_status()
    if json.loads(response.json()["choices"][0]["message"]["content"]) != {"ok": True}:
        raise ValueError("invalid structured output")
    response = client.post(
        "chat/completions",
        json={
            "model": model,
            "messages": [{"role": "user", "content": "Call stage0_echo with ok=true."}],
            "tools": [
                {"type": "function", "function": {"name": "stage0_echo", "parameters": schema}}
            ],
            "tool_choice": {"type": "function", "function": {"name": "stage0_echo"}},
        },
    )
    response.raise_for_status()
    call = response.json()["choices"][0]["message"]["tool_calls"][0]
    if call["function"]["name"] != "stage0_echo":
        raise ValueError("unexpected tool")
    if json.loads(call["function"]["arguments"]) != {"ok": True}:
        raise ValueError("unexpected tool arguments")
    messages = [
        {"role": "user", "content": "Call stage0_echo with ok=true."},
        response.json()["choices"][0]["message"],
        {"role": "tool", "tool_call_id": call["id"], "content": json.dumps({"ok": True})},
    ]
    final = client.post("chat/completions", json={"model": model, "messages": messages})
    final.raise_for_status()
    if not final.json()["choices"][0]["message"].get("content"):
        raise ValueError("missing final response")
    return {"structured_output": "passed", "tool_round_trip": "passed"}


def main() -> None:
    names = ("STAGE0_MODEL_URL", "STAGE0_MODEL_NAME", "STAGE0_MODEL_KEY")
    if not all(os.environ.get(name) for name in names):
        print(json.dumps({"status": "blocked", "reason": "missing_model_configuration"}))
        raise SystemExit(2)
    try:
        with httpx.Client(
            base_url=os.environ[names[0]].rstrip("/") + "/",
            headers={"Authorization": "Bearer " + os.environ[names[2]]},
            timeout=20,
            trust_env=False,
        ) as client:
            print(json.dumps(probe(client, os.environ[names[1]])))
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as error:
        # Never emit request headers, response bodies, URLs or raw exception text.
        print(json.dumps({"status": "failed", "category": classify_error(error)}))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
