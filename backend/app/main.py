"""FastAPI entry point for the AI Response Validation System."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI

from backend.app.schemas import EvaluationSubmission, KnowledgeSearchRequest
from backend.app.storage import initialize_database, save_submission


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize persistent storage before the API accepts requests."""
    initialize_database()
    yield


app = FastAPI(
    title="AI Response Validation API",
    description=(
        "Validate AI-generated responses through relevance, factual accuracy, "
        "hallucination-safety and completeness judges; retrieve reference evidence; "
        "and persist structured evaluations for dashboard and PDF reporting."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Return API liveness information."""
    return {"status": "ok", "service": "ai-response-validation-api"}


@app.post("/submissions", status_code=201, tags=["Submissions"])
def create_submission(submission: EvaluationSubmission) -> dict[str, str]:
    """Validate and save an input without running the judge workflow.

    Use POST /evaluations to run the complete four-judge evaluation workflow.
    """
    saved = save_submission(submission.model_dump())
    return {
        **saved,
        "status": "accepted",
        "message": (
            "Submission stored successfully. "
            "Use POST /evaluations to run automated evaluation."
        ),
    }


@app.post("/knowledge-base/search", tags=["Reference Knowledge Base"])
def search_knowledge_base(request: KnowledgeSearchRequest) -> dict:
    """Retrieve candidate reference passages from the local vector store."""
    from backend.app.knowledge_base import search_reference

    matches = search_reference(request.query, request.top_k)

    return {
        "query": request.query,
        "match_count": len(matches),
        "matches": matches,
        "notice": "Retrieved passages are candidate evidence and require evaluation.",
    }


from backend.app.evaluation_api import router as evaluation_router  # noqa: E402

app.include_router(evaluation_router)
