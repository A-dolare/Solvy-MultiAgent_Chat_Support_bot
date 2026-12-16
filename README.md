# Solvy — Multi-Agent Chat Support Bot

Solvy is a FastAPI support API with a LangGraph primary/fallback model workflow.
The model provider is Groq, accessed through the OpenAI-compatible LangChain
client. No shell, filesystem, database-query, or browsing tools are exposed to
the model.

Demo API documentation: https://solvy-multiagent-chat-support-bot.onrender.com/docs

## Access and local development

1. Copy `.env.example` to `.env`.
2. Set `OPENAI_API_KEY` to a dedicated Groq provider key.
3. Set `API_ACCESS_KEY` to a randomly generated private value of at least 32
   characters. Generate one with `uv run python -c "import secrets; print(secrets.token_urlsafe(32))"`.
   Do not commit this value, post it publicly, or embed it in frontend code.
4. Run `uv sync --frozen`.
5. Run `uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers`.
6. Open `/docs`, click **Authorize**, and enter your API access key. Then open
   **POST /chat → Try it out**, enter a message, and click **Execute**.

API callers must send the private key in the `X-API-Key` header. The model
provider key and API access key are separate secrets.

`/chat`, `/metrics`, and `/cache/stats` require authentication. Missing or
incorrect keys return 401; an unconfigured or too-short server key returns 503.
The health check and API schema remain public. Health reports degraded when the
access key is not configured. Existing screenshots show the older demo.

## Request flow and protections

- Authenticate protected requests before parsing their JSON.
- Enforce a 64 KiB total request-body limit, including chunked requests, and a
  10-second body-reading deadline.
- Validate message length (1–10,000 characters) and conversation labels (1–64
  letters, digits, underscores, or hyphens). Labels do not provide identity or
  conversation memory.
- Apply basic prompt-pattern checks and mask recognized emails, phone numbers,
  card/SSN patterns, known credential formats, and explicit secret assignments.
- Admit at most two concurrent model workflows per process.
- Atomically reserve a daily provider-attempt allowance before calling models.
- Invoke the primary model asynchronously; attempt the fallback on failure.
- Cap each response at 512 output tokens by default, with 15-second SDK request
  timeouts and a 35-second overall workflow deadline.
- Apply output filters and return a response without caching chat content.

Prompt filters are heuristic and can be bypassed. They do not detect every name,
address, identifier, or secret. Never submit confidential information. A system
instruction guides model behavior but is not a security boundary.

Chat caching is disabled to avoid cross-visitor response reuse and cache-hit
information leaks. The standalone cache utility has bounded capacity, expiry
cleanup, case-sensitive keys, and no stored plaintext query.

Content tracing is disabled in the application and explicitly around graph
execution, including when old tracing environment variables are still set.
Application logs omit chat messages, conversation labels, and raw provider
exceptions. Validation errors omit rejected input. These changes do not erase
old traces/logs or stop the model provider receiving the filtered prompt.

## Usage limits and deployment

`render.yml` configures one worker, disabled forwarded-header trust, tracing
disabled, and a generated private API access key. For an existing manually
configured Render service, apply the settings and start command yourself; editing
the file alone may not update that service.

Important settings (see `.env.example`):

| Setting | Default | Purpose |
| --- | --- | --- |
| API_ACCESS_KEY | Empty; protected routes fail closed | Private caller access |
| MAX_DAILY_MODEL_REQUESTS | 200 | Daily worst-case provider-attempt allowance |
| MAX_OUTPUT_TOKENS | 512 | Maximum output tokens per provider call |
| MAX_CONCURRENT_REQUESTS | 2 | Active workflows per process |
| REQUEST_TIMEOUT_SECONDS | 35 | Overall model workflow deadline |
| MAX_REQUEST_BYTES | 65536 | Maximum total request body |
| QUOTA_DB_PATH | OS temporary directory | SQLite usage ledger |
| RATE_LIMIT | 20/minute | Per-connection-IP request limit |
| MAX_RETRIES | 3 | Values above 1 enable one fallback attempt |

A request reserves two attempts when fallback is enabled, even if the primary
succeeds. Failures/timeouts are not refunded because they may have consumed
provider resources. At default settings, the daily allowance admits at most 100
chat workflows. The quota resets at midnight UTC and survives process restarts
only while its database file remains available.

**The Render free-service filesystem is ephemeral.** Redeployments or instance
replacement can erase the ledger. Multiple instances have separate ledgers.
This application quota is not a durable account-wide spending limit. Configure
provider-side usage/billing controls, use a dedicated provider key, and use a
persistent/shared budget store before scaling. Do not run multiple workers or
replicas without revisiting concurrency and rate-limit storage.

Forwarded IP headers are intentionally not trusted by the supplied start
commands. Behind Render, visitors may share a proxy-IP rate-limit bucket. This
conservative configuration avoids spoofed forwarded-header identities. Configure
trusted proxy handling only after verifying the deployment's proxy chain.

The private access key makes this a restricted demo. For unrestricted public
access, implement individual authentication and per-user budgets; publishing the
shared key removes its protection.

Before deployment:
- Configure `API_ACCESS_KEY` in the Render dashboard if not managed by a Blueprint.
- Keep the Groq key private and apply provider-side limits.
- Review historical LangSmith traces/sharing and delete sensitive retained data.
- Redeploy the reviewed changes. They do not update the running service by themselves.

The current package metadata omits the author's email. Existing Git history,
GitHub metadata, and external copies may still contain it.

## Verification

Run `uv run pytest tests/test_security_regressions.py -q`.

The regression tests use fake model clients and temporary quota databases.
They cover authentication before parsing, body/field limits, quota persistence
and concurrency, closed behavior on storage failures, workflow admission,
responsive health checks, timeouts, cache eviction, PII patterns, sanitized
errors, asynchronous fallback, and tracing suppression. They do not contact a
provider or load-test the public deployment.

## Stack

Python 3.12+, FastAPI, Uvicorn, LangGraph, LangChain OpenAI-compatible integration,
Pydantic Settings, SlowAPI, SQLite, Docker, and Render.
