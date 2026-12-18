# Switching the AI model provider

The application logic is provider-neutral. Change only the `LLM_*` values in `.env`, then rebuild the two Python services:

```bash
nano .env
docker compose up -d --build agent worker
```

Use one of these configurations:

**Ollama**
```dotenv
LLM_PROVIDER_NAME=Ollama
LLM_API_STYLE=openai
LLM_BASE_URL=http://ollama:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=qwen3:8b
```

**Groq**
```dotenv
LLM_PROVIDER_NAME=Groq
LLM_API_STYLE=openai
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=YOUR_GROQ_API_KEY
LLM_MODEL=YOUR_GROQ_MODEL_ID
```

**Claude**
```dotenv
LLM_PROVIDER_NAME=Claude
LLM_API_STYLE=anthropic
LLM_BASE_URL=https://api.anthropic.com/v1
LLM_API_KEY=YOUR_ANTHROPIC_API_KEY
LLM_MODEL=YOUR_CLAUDE_MODEL_ID
```

**OpenRouter**
```dotenv
LLM_PROVIDER_NAME=OpenRouter
LLM_API_STYLE=openai
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_API_KEY=YOUR_OPENROUTER_API_KEY
LLM_MODEL=YOUR_OPENROUTER_MODEL_ID
```

For other services, use `openai` style when they implement `/chat/completions`; use `anthropic` only for the native Anthropic Messages API. `LLM_BASE_URL` is the API base, not the full `/chat/completions` path.

OpenCode is a coding-agent runtime/CLI, not a single standardized model API. To use an OpenCode-backed service, expose a compatible HTTP API and point `LLM_BASE_URL` at that API. This package does not launch the OpenCode CLI.

The selected model must support tool calling for full evidence-gathering investigations. JSON-mode support differs by provider; the adapter also asks for strict JSON in the prompt.
