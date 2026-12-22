"""E07 story 1: `POST /search` and `GET /health` over one SearchPipeline (CT-14, CT-15, AD-2, AD-15).

Run locally: `uv run python -m api.app --config configs/serving.yaml` (binds 127.0.0.1:8000).
The API adds request bounds, the error envelope and serialization only. Ranking, verdicts, constraint states,
confidence, explanations, degraded modes and timings come from the pipeline. `excluded` is served only with
`include_excluded`; `timings_ms` only with `debug_timings`, as every CT-18 key (a stage that did not run: 0.0).
"""

# No `from __future__ import annotations`: FastAPI must see the config-built request model in `search`.
import argparse
import uuid
from pathlib import Path
from typing import Any, Literal

import yaml
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, create_model
from starlette.exceptions import HTTPException

from substituterank.inference.pipeline import (
    STAGES,
    RetrievalUnavailable,
    SearchPipeline,
    SearchRequest,
    SearchResponse,
    SearchResult,
)


class Error(BaseModel):
    code: str
    message: str
    request_id: str


class ErrorEnvelope(BaseModel):
    error: Error


class Artifact(BaseModel):
    kind: Literal["model", "index"]
    id: str
    schema_version: int


class Health(BaseModel):
    status: Literal["healthy", "degraded"]
    system: str
    degraded: list[str]
    artifacts: list[Artifact]
    loaded_stages: list[str]
    absent_stages: list[str]
    refused: dict[str, str]
    fallback_counts: dict[str, int]


class SearchReply(SearchResponse):
    """The pipeline's response as served; `excluded` only with `include_excluded`, `timings_ms` only with
    `debug_timings`."""

    excluded: list[SearchResult] | None = None
    timings_ms: dict[str, float] | None = None


def request_model(cfg: dict[str, Any]) -> type[BaseModel]:
    """CT-15 request with the serving.yaml bounds; FastAPI rejects a bad request before the handler (FP-8)."""
    top_k_max = int(cfg["top_k_max"])
    return create_model(
        "SearchBody", __config__=ConfigDict(extra="forbid"),
        query=(str, Field(min_length=1, max_length=int(cfg["max_query_chars"]), pattern=r"\S")),
        top_k=(int, Field(top_k_max, ge=1, le=top_k_max)),
        rerank_k=(Literal[tuple(cfg["rerank_k_choices"])] | None, None),  # type: ignore[valid-type]
        violation_policy=(Literal["filter", "demote"] | None, None),  # None: the pipeline's configured policy
        include_excluded=(bool, False),
        debug_timings=(bool, False))


def envelope(status: int, code: str, message: str) -> JSONResponse:
    error = {"code": code, "message": message, "request_id": uuid.uuid4().hex}
    return JSONResponse({"error": error}, status_code=status)


def invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Field path and pydantic message only, never the input value."""
    parts = [f"{'.'.join(str(p) for p in e['loc'][1:]) or 'body'}: {e['msg']}" for e in exc.errors()]
    return envelope(422, "invalid_request", "; ".join(parts))


def retrieval_unavailable(_request: Request, _exc: RetrievalUnavailable) -> JSONResponse:
    return envelope(503, RetrievalUnavailable.code, "no retrieval branch returned results (FP-7)")


def http_error(_request: Request, exc: HTTPException) -> JSONResponse:
    return envelope(exc.status_code, f"http_{exc.status_code}", str(exc.detail))


def internal_error(_request: Request, _exc: Exception) -> JSONResponse:
    return envelope(500, "internal_error", "internal error; see the server log")


def create_app(config_path: str | Path) -> FastAPI:
    """Load serving.yaml and one SearchPipeline (AD-9 startup check inside `from_config`)."""
    cfg = yaml.safe_load(Path(config_path).read_text())
    system = SearchRequest(query="startup check", system=cfg["system"]).system  # a bad system fails at startup
    body_model = request_model(cfg)
    app = FastAPI(title="SubstituteRank search API", version="0.1.0")
    app.state.pipeline = SearchPipeline.from_config(cfg["pipeline_config"])
    app.add_exception_handler(RequestValidationError, invalid_request)
    app.add_exception_handler(RetrievalUnavailable, retrieval_unavailable)
    app.add_exception_handler(HTTPException, http_error)
    app.add_exception_handler(Exception, internal_error)
    errors: dict[int | str, dict[str, Any]] = {422: {"model": ErrorEnvelope}, 503: {"model": ErrorEnvelope}}

    @app.post("/search", response_model=SearchReply, responses=errors)
    def search(body: body_model) -> JSONResponse:  # type: ignore[valid-type]
        response = app.state.pipeline.search(SearchRequest(query=body.query, system=system, top_k=body.top_k,
                                                           rerank_k=body.rerank_k,
                                                           violation_policy=body.violation_policy))
        reply = response.model_dump(mode="json")
        timings = reply.pop("timings_ms")
        if not body.include_excluded:
            del reply["excluded"]
        if body.debug_timings:
            reply["timings_ms"] = {**dict.fromkeys([*STAGES, "total"], 0.0), **timings}
        return JSONResponse(reply)

    @app.get("/health", response_model=Health)
    def health() -> Health:
        h = app.state.pipeline.health
        return Health(system=system, artifacts=h["manifests"], status=h["status"], degraded=h["degraded"],
                      loaded_stages=h["loaded_stages"], absent_stages=h["absent_stages"], refused=h["refused"],
                      fallback_counts=h["fallback_counts"])

    return app


def main(argv: list[str] | None = None) -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description="Serve the SubstituteRank search API locally")
    parser.add_argument("--config", default="configs/serving.yaml")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    uvicorn.run(create_app(args.config), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
