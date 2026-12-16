"""Authenticated, resource-bounded support API. Chat content is never traced."""
import asyncio
import os
from contextlib import asynccontextmanager

# Defense in depth: disable SDK tracing even when old deployment env vars remain.
for name in ("LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING"):
    os.environ[name] = "false"

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from app.access import RequestGuard, require_access
from app.agent import ProductionAgent
from app.config import get_settings
from app.models import ChatRequest, ChatResponse, HealthResponse, MetricsResponse
from app.monitoring import get_logger, MetricsCollector, RequestTimer
from app.quota import DailyQuota
from app.security import SecurityPipeline

security = None
metrics = None
agent = None
quota = None
active_requests = 0
logger = get_logger()

@asynccontextmanager
async def lifespan(app):
    global security, metrics, agent, quota, active_requests
    settings = get_settings()
    security = SecurityPipeline()
    metrics = MetricsCollector()
    agent = ProductionAgent()
    quota = DailyQuota(settings.quota_db_path, settings.max_daily_model_requests)
    active_requests = 0
    logger.info("Service started; content tracing and chat caching disabled.")
    yield
    logger.info("Service stopped.")

limiter = Limiter(key_func=get_remote_address)
app = FastAPI(title="Solvy Support API", version="1.1.0", lifespan=lifespan)
app.state.limiter = limiter
app.add_middleware(RequestGuard)

@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request, exc):
    return JSONResponse({"detail": "Too many requests. Please slow down."}, 429)

@app.exception_handler(RequestValidationError)
async def validation_handler(request, exc):
    # FastAPI's default validation detail includes the rejected raw input.
    return JSONResponse({"detail": "Invalid request. Check the documented field limits."}, 422)

@app.post("/chat", response_model=ChatResponse, dependencies=[Depends(require_access)])
@limiter.limit(get_settings().rate_limit)
async def chat(request: Request, body: ChatRequest):
    global active_requests
    settings = get_settings()
    allowed, cleaned, notes = security.check_input(body.message)
    if not allowed or not cleaned:
        raise HTTPException(400, "Message rejected by input filters.")
    # No await between check and increment: admission is atomic on this event loop.
    # Run exactly one worker per instance (deployment commands enforce this).
    if active_requests >= settings.max_concurrent_requests:
        raise HTTPException(503, "Service busy. Please try again shortly.")
    active_requests += 1
    try:
        attempts = 2 if settings.max_retries > 1 else 1
        try:
            admitted = await asyncio.to_thread(quota.reserve, attempts)
        except Exception:
            logger.error("Usage budget unavailable; request rejected.")
            raise HTTPException(503, "Usage budget unavailable.") from None
        if not admitted:
            raise HTTPException(429, "Daily service usage limit reached.")
        with RequestTimer() as timer:
            try:
                result = await asyncio.wait_for(
                    agent.ainvoke(cleaned), timeout=settings.request_timeout_seconds
                )
            except TimeoutError:
                metrics.record_request(latency_ms=timer.elapsed_ms, error=True)
                raise HTTPException(504, "Response timed out. Please try again later.") from None
            except Exception:
                # Never log SDK exceptions: they may contain request content or credentials.
                logger.error("Model invocation failed.")
                metrics.record_request(latency_ms=timer.elapsed_ms, error=True)
                raise HTTPException(503, "Model service unavailable.") from None
            if result.get("error"):
                metrics.record_request(latency_ms=timer.elapsed_ms, error=True)
                raise HTTPException(503, "Model service unavailable.")
            response, warnings = security.check_output(result["response"])
        metrics.record_request(
            latency_ms=timer.elapsed_ms,
            input_tokens=int(len(cleaned.split()) * 1.3),
            output_tokens=int(len(response.split()) * 1.3),
        )
        return ChatResponse(response=response, thread_id=body.thread_id,
                            model_used=result["model_used"], cached=False,
                            processing_time_ms=round(timer.elapsed_ms, 2),
                            security_notes=notes + warnings)
    finally:
        active_requests -= 1

@app.get("/health", response_model=HealthResponse)
async def health():
    checks = {"agent": agent is not None, "security": security is not None,
              "quota": quota is not None,
              "access": len(get_settings().api_access_key.get_secret_value()) >= 32}
    return HealthResponse(status="healthy" if all(checks.values()) else "degraded",
                          environment=get_settings().app_env, checks=checks)

@app.get("/metrics", response_model=MetricsResponse, dependencies=[Depends(require_access)])
async def get_metrics():
    return MetricsResponse(**metrics.summary)

@app.get("/cache/stats", dependencies=[Depends(require_access)])
async def cache_stats():
    return {"enabled": False, "cached_entries": 0}
