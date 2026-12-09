# Solvy — Multi-Agent Chat Support Bot

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-agent-1C3C3C)
![Status](https://img.shields.io/badge/status-deployed%20to%20production-brightgreen)

**The app is now deployed to production on Render, Try it out : https://solvy-multiagent-chat-support-bot.onrender.com/docs**

### How to use the bot

1. On the webpage, open the **Chat** dropdown and click **Try it out**.
2. In the JSON request body, update the `message` value with a query, such as `what is python` or `what is langgraph`.
3. You can also try a prompt injection or sample PII input, then repeat a query to check whether it hits the cache.
4. Click **Execute**. Your response will appear under **Responses**.
5. for visual reference view the webpage folder 

Solvy is a chat support bot that uses a LangGraph-powered FastAPI service to answer user questions. It uses a primary language model and switches to a fallback model if the primary fails, helping keep responses available. This multi-agent setup provides a backup path for handling support requests, with a graceful error response if both models fail. The service also includes request filtering, response caching, rate limiting, and observability.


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
  app.py
  
src/
  solvy_multiagent_chat_support_bot/
    __init__.py   Current console-command placeholder

tests/            Placeholder test modules
  feature-tests.py

webpage/
  docs-ui.json
  response-for-chat.PNG
  response-for-cache.PNG
  response-for-health.PNG
  response-for-matrics.PNG
  schemas-from-models-code-in-ui-1.PNG
  schemas-from-models-code-in-ui-2.PNG
  Webpage-health-status.PNG
  package-lock.json

.env
.env.example      Environment variable template
pyproject.toml    Project metadata and dependencies
uv.lock           Locked dependency versions
Dockerfile
docker-compose.yml
render.yml
.gitignore
.dockerignore
.gitattribures
.dockerignore
.python-version
pyproject.toml
~~~

