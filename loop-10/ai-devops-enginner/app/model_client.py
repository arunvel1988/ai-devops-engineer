"""Vendor-neutral LLM adapter used by UADE investigation and project agents.

OpenAI-compatible: Ollama, Groq, OpenAI, OpenRouter, vLLM, LM Studio, etc.
Native Anthropic: Claude Messages API. Add new providers here, not in agent logic.
"""
import json
import httpx
from . import config


def _auth_headers(style):
    headers = {"content-type": "application/json"}
    if style == "anthropic":
        headers["anthropic-version"] = "2023-06-01"
        if config.LLM_API_KEY:
            headers["x-api-key"] = config.LLM_API_KEY
    elif config.LLM_API_KEY:
        headers["Authorization"] = f"Bearer {config.LLM_API_KEY}"
    return headers


def _to_anthropic(messages):
    system = []
    converted = []
    for item in messages:
        role = item.get("role")
        if role == "system":
            system.append(str(item.get("content") or ""))
        elif role == "tool":
            converted.append({"role": "user", "content": [{
                "type": "tool_result",
                "tool_use_id": item.get("tool_call_id", ""),
                "content": str(item.get("content") or "")
            }]})
        elif role in ("user", "assistant"):
            content = item.get("content") or ""
            blocks = []
            if content:
                blocks.append({"type": "text", "text": str(content)})
            for call in item.get("tool_calls") or []:
                fn = call.get("function") or {}
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except Exception:
                    args = {}
                blocks.append({"type": "tool_use", "id": call.get("id") or "tool-call",
                               "name": fn.get("name") or "unknown", "input": args})
            if blocks:
                converted.append({"role": role, "content": blocks if role == "assistant" else str(content)})
    return "\n\n".join(x for x in system if x), converted


def _anthropic_tools(tools):
    converted = []
    for item in tools or []:
        fn = item.get("function") or {}
        converted.append({
            "name": fn.get("name") or "unknown",
            "description": fn.get("description") or "",
            "input_schema": fn.get("parameters") or {"type": "object", "properties": {}}
        })
    return converted


async def chat(messages, *, tools=None, response_format=None,
               temperature=0.1, max_tokens=None, timeout=None, model_override=None):
    style = config.LLM_API_STYLE
    if style not in {"openai", "anthropic"}:
        raise RuntimeError("LLM_API_STYLE must be 'openai' or 'anthropic'")
    base = config.LLM_BASE_URL.rstrip("/")
    model = model_override or config.LLM_MODEL
    if not base or not model:
        raise RuntimeError("LLM_BASE_URL and LLM_MODEL must be configured")
    max_tokens = max_tokens or config.LLM_MAX_TOKENS
    timeout = timeout or config.LLM_TIMEOUT

    # Use Ollama's native API for Qwen3 so think=false is explicit and tool
    # calls/reasoning are decoded using Ollama's native response structure.
    if config.LLM_PROVIDER_NAME.strip().lower() == "ollama" and style == "openai":
        native_base = base[:-3] if base.endswith("/v1") else base
        native_messages = []
        for item in messages:
            role = item.get("role")
            entry = {"role": role, "content": item.get("content") or ""}
            if role == "tool":
                entry["tool_name"] = item.get("name") or "unknown"
            if role == "assistant" and item.get("tool_calls"):
                calls = []
                for call in item.get("tool_calls") or []:
                    fn = call.get("function") or {}
                    try:
                        args = json.loads(fn.get("arguments") or "{}")
                    except Exception:
                        args = {}
                    calls.append({"function": {"name": fn.get("name") or "unknown", "arguments": args}})
                entry["tool_calls"] = calls
            native_messages.append(entry)
        payload = {"model": model, "messages": native_messages, "stream": False,
                   "think": False,
                   "options": {"temperature": temperature, "num_predict": max_tokens, "num_ctx": 4096}}
        if tools:
            payload["tools"] = tools
        if response_format:
            payload["format"] = "json"
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(f"{native_base}/api/chat", headers={"content-type": "application/json"}, json=payload)
            response.raise_for_status()
            raw = response.json()
            message = raw.get("message") or {}
            tool_calls = []
            for index, call in enumerate(message.get("tool_calls") or []):
                fn = call.get("function") or {}
                tool_calls.append({"id": call.get("id") or f"ollama-call-{index}", "type": "function",
                    "function": {"name": fn.get("name") or "unknown", "arguments": json.dumps(fn.get("arguments") or {})}})
            return {"content": message.get("content") or "", "reasoning": message.get("thinking") or "", "tool_calls": tool_calls}

    async with httpx.AsyncClient(timeout=timeout) as client:
        if style == "anthropic":
            system, converted = _to_anthropic(messages)
            if response_format:
                system += "\n\nReturn only one valid JSON object. Do not include markdown."
            payload = {"model": model, "messages": converted,
                       "max_tokens": max_tokens, "temperature": temperature}
            if system:
                payload["system"] = system
            if tools:
                payload["tools"] = _anthropic_tools(tools)
                payload["tool_choice"] = {"type": "auto"}
            url = base if base.endswith("/messages") else f"{base}/messages"
            response = await client.post(url, headers=_auth_headers(style), json=payload)
            response.raise_for_status()
            raw = response.json()
            text_parts, tool_calls = [], []
            for block in raw.get("content", []):
                if block.get("type") == "text":
                    text_parts.append(block.get("text", ""))
                elif block.get("type") == "tool_use":
                    tool_calls.append({
                        "id": block.get("id"), "type": "function",
                        "function": {"name": block.get("name"),
                                     "arguments": json.dumps(block.get("input") or {})}
                    })
            return {"content": "\n".join(text_parts), "tool_calls": tool_calls}

        # OpenAI-compatible API. Base URL should include /v1 where required.
        url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
        payload = {"model": model, "messages": messages,
                   "temperature": temperature, "max_tokens": max_tokens}
        if tools:
            payload.update({"tools": tools, "tool_choice": "auto"})
        if response_format:
            payload["response_format"] = response_format
        response = await client.post(url, headers=_auth_headers(style), json=payload)
        response.raise_for_status()
        message = response.json()["choices"][0]["message"]
        return {"content": message.get("content") or "",
                "reasoning": message.get("reasoning") or "",
                "tool_calls": message.get("tool_calls") or []}
