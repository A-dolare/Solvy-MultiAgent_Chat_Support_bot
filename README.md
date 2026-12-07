# Solvy — Multi-Agent Chat Support Bot

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-agent-1C3C3C)
![Status](https://img.shields.io/badge/status-in%20progress-orange)

A FastAPI service that exposes a LangGraph-powered chat endpoint, with primary and fallback OpenAI models, request filtering, response caching, rate limiting, and basic observability.

## Intended request workflow

~~~mermaid
flowchart LR
    C[Client request] --> API[FastAPI service]
    API --> RL[Rate limiting]
    RL --> SEC[Input security<br/>injection checks + PII masking]
    SEC --> CACHE{Cache lookup}
    CACHE -->|Hit| CACHED[Cached response]
    CACHE -->|Miss| PRIMARY[Primary model]
    PRIMARY -->|Success| VALIDATE[Output validation]
    PRIMARY -->|Failure| RETRY[Retry / fallback policy]
    RETRY --> SECONDARY[Secondary model]
    SECONDARY -->|Success| VALIDATE
    SECONDARY -->|Failure| ERROR[Graceful error response]
    VALIDATE --> STORE[Cache validated response]
    STORE --> OBS[Metrics + JSON logs]
    CACHED --> OBS
    ERROR --> OBS
    OBS --> JSON[JSON response]

    DOCKER[Docker deployment] -. packages and runs .-> API
~~~

Docker is the service runtime and deployment layer, not a step performed for every request. The diagram describes the target flow; the current repository has not wired these modules into a running FastAPI endpoint yet.

## What’s the project plan

- **LangGraph agent** — invokes a primary chat model, can route to a fallback model, and has a graceful error-response node.
- **Security pipeline** — checks for common prompt-injection patterns, cleans selected delimiters, masks recognized PII, and validates model output.
- **Response cache** — process-local, in-memory cache with a configurable TTL and case-insensitive query keys.
- **Configuration** — environment-based settings loaded through Pydantic Settings.
- **Monitoring utilities** — JSON-formatted logs, request timing, and in-memory counters for requests, errors, latency, estimated tokens, and cache hits.
- **API schemas** — Pydantic request, response, health, metrics, and error models.

## Current Tech stack 

- Python 3.12+
- FastAPI and Uvicorn
- LangGraph
- LangChain OpenAI and Anthropic integrations
- LangSmith
- Pydantic Settings and python-dotenv
- SlowAPI for rate limiting
- pytest and HTTPX for development


## Project structure

~~~text
app/
  agent.py
  cache.py
  config.py 
  models.py
  monitoring.py     
  security.py
  
src/
  solvy_multiagent_chat_support_bot/
    __init__.py   Current console-command placeholder

tests/            Placeholder test modules
.env.example      Environment variable template
pyproject.toml    Project metadata and dependencies
uv.lock           Locked dependency versions
~~~

