"""HTTP API for the drug interaction graph assistant. Swagger UI at /docs, OpenAPI at /openapi.json.

Identity comes from the X-User-Id header set by the gateway; the role comes from the user record.
"""

from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import mcp_server
from app import tools as graph_tools
from app.agent import REFUSAL_TEXT, GraphAgent
from app.config import Settings, get_settings
from app.llm import RouterModel, build_model
from app.seed import seed
from app.store import Store, build_store

app = FastAPI(
    title="Drug Interaction Graph Assistant (ch23)",
    version="0.1.0",
    description="Answers research questions with a graph path and supporting passages. Questions with no graph "
                "path are marked unsupported; dosing and clinical questions are refused. Synthetic data only."
               )


class QuestionIn(BaseModel):
    question: str = Field(min_length=1, max_length=500, examples=["Which pathways does Veloxan affect?"])


class HopOut(BaseModel):
    source: str
    relation: str
    target: str


class PassageOut(BaseModel):
    id: str
    title: str
    text: str
    score: int


class AnswerOut(BaseModel):
    status: str = Field(description="supported, unsupported or refused")
    answer: str | None
    template: str | None
    paths: list[list[HopOut]]
    passages: list[PassageOut]
    trace: list[str]
    elapsed_ms: float


class PaperIn(BaseModel):
    id: str = Field(min_length=1, max_length=40, examples=["PAP-901"])
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=2000)
    entities: list[str] = Field(default_factory=list, max_length=20)


class PaperOut(BaseModel):
    id: str
    title: str
    text: str
    entities: list[str]


class NodeOut(BaseModel):
    id: str
    kind: str
    name: str
    aliases: list[str]


class ErrorOut(BaseModel):
    code: str
    message: str


_state: dict[str, Any] = {}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def get_store() -> Store:
    return _state["store"]


def current_user(request: Request) -> dict[str, Any]:
    user_id = request.headers.get("X-User-Id")
    if not user_id:
        raise ApiError(401, "unauthenticated", "X-User-Id header is required")
    user = get_store().get("user", user_id)
    if user is None:
        raise ApiError(401, "unauthenticated", "unknown user")
    return user


def refuse_clinical(*texts: str) -> None:
    """Dosing and clinical text is refused on every route that takes text, as in the agent."""
    if any(graph_tools.is_clinical(text) for text in texts):
        raise ApiError(422, "refused", REFUSAL_TEXT)


def require_role(user: dict[str, Any], roles: set[str]) -> None:
    if user["role"] not in roles:
        raise ApiError(403, "forbidden", f"role {user['role']} cannot perform this action")


@app.on_event("startup")
def startup() -> None:
    settings: Settings = get_settings()
    store = build_store(settings.database_url)
    seed(store)
    model: RouterModel = build_model(settings)
    _state.update(store=store, agent=GraphAgent(store, model, settings))
    mcp_server.bind(store, model)


@app.exception_handler(ApiError)
async def api_error(request: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content={"code": exc.code, "message": exc.message})


@app.get("/health/live", tags=["health"], summary="Liveness probe")
def live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"], summary="Readiness probe")
def ready() -> dict[str, str]:
    return {"status": "ok", "store": "postgres" if get_settings().database_url else "memory"}


@app.post("/v1/questions", response_model=AnswerOut, tags=["questions"],
          summary="Ask a research question; get graph paths and passages, or unsupported / refused",
          responses={401: {"model": ErrorOut}})
def ask(body: QuestionIn, user: dict[str, Any] = Depends(current_user)) -> AnswerOut:
    result = _state["agent"].ask(body.question)
    return AnswerOut(status=result.status, answer=result.answer, template=result.template,
                     paths=[[HopOut(**h) for h in p] for p in result.paths],
                     passages=[PassageOut(**p) for p in result.passages], trace=result.trace,
                     elapsed_ms=result.elapsed_ms)


@app.get("/v1/paths", response_model=list[HopOut], tags=["graph"],
         summary="Shortest graph path between two named entities (up to 3 hops)",
         responses={401: {"model": ErrorOut}})
def path(source: str = Query(min_length=2, max_length=80), target: str = Query(min_length=2, max_length=80),
         user: dict[str, Any] = Depends(current_user)) -> list[HopOut]:
    refuse_clinical(source, target)
    entities = graph_tools.find_entities(get_store(), source) + graph_tools.find_entities(get_store(), target)
    if len(entities) < 2:
        return []
    return [HopOut(**h) for h in graph_tools.shortest_path(get_store(), entities[0]["id"], entities[1]["id"], get_settings().max_depth)]


@app.get("/v1/entities", response_model=list[NodeOut], tags=["graph"],
         summary="Find graph nodes named in a text", responses={401: {"model": ErrorOut}})
def entities(q: str = Query(min_length=2, max_length=200), user: dict[str, Any] = Depends(current_user)) -> list[NodeOut]:
    refuse_clinical(q)
    return [NodeOut(id=n["id"], kind=n["kind"], name=n["name"], aliases=n.get("aliases", []))
            for n in graph_tools.find_entities(get_store(), q)]


@app.get("/v1/passages", response_model=list[PassageOut], tags=["passages"],
         summary="Supporting papers that match the query", responses={401: {"model": ErrorOut}})
def passages(q: str = Query(min_length=2, max_length=200), user: dict[str, Any] = Depends(current_user)) -> list[PassageOut]:
    refuse_clinical(q)
    return [PassageOut(**p) for p in graph_tools.search_passages(get_store(), q, [])]


@app.post("/v1/papers", response_model=PaperOut, status_code=201, tags=["sources"],
          summary="Add a paper to the passage index (data curators only)",
          responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def add_paper(body: PaperIn, user: dict[str, Any] = Depends(current_user)) -> PaperOut:
    require_role(user, {"curator"})
    if graph_tools.is_clinical(body.text):
        raise ApiError(422, "rejected", "paper text contains dosing or clinical content")
    paper = get_store().put("paper", body.model_dump())
    return PaperOut(**paper)


@app.get("/v1/query-log", tags=["audit"], summary="Every query and its result (medical reviewers and curators)",
         responses={401: {"model": ErrorOut}, 403: {"model": ErrorOut}})
def query_log(user: dict[str, Any] = Depends(current_user)) -> list[dict[str, Any]]:
    require_role(user, {"medical_reviewer", "curator"})
    return get_store().list("query_log")


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception) -> JSONResponse:  # pragma: no cover
    return JSONResponse(status_code=500, content={"code": "internal", "message": "unexpected error"})
