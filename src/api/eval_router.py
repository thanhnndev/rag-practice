"""Evaluation API router — proxies Langfuse dataset/experiment/score APIs through admin auth."""

import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, status

from src.core.auth import require_admin
from src.core.config import (
    LANGFUSE_ENABLED,
    LANGFUSE_HOST,
    LANGFUSE_PUBLIC_KEY,
    LANGFUSE_SECRET_KEY,
)
from src.core.langfuse_api import SINCE_FOREVER, fetch_pages, parse_io
from src.db.models import User
from src.db.schemas import (
    EvalDatasetItem,
    EvalDatasetResponse,
    EvalExperimentItem,
    EvalGenerateTestCasesRequest,
    EvalGenerateTestCasesResponse,
    EvalRunRagasRequest,
    EvalRunRagasResponse,
    EvalRunRequest,
    EvalRunResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin/evaluations", tags=["evaluations"], redirect_slashes=False)

# Persistent experiment state tracking (survives container restarts via Docker volume)
_STATE_DIR = Path(__file__).resolve().parents[2] / "data" / "eval"
_STATE_DIR.mkdir(parents=True, exist_ok=True)
_STATE_FILE = _STATE_DIR / "experiment_state.json"


def _load_state() -> dict[str, dict]:
    """Load experiment state from persistent storage."""
    if _STATE_FILE.exists():
        try:
            with open(_STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _save_state(run_name: str, state: dict):
    """Save experiment state to persistent storage."""
    cache = _load_state()
    cache[run_name] = state
    try:
        # Handle NaN values (not valid JSON)
        import math
        def sanitize(obj):
            if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
                return 0.0
            if isinstance(obj, dict):
                return {k: sanitize(v) for k, v in obj.items()}
            if isinstance(obj, list):
                return [sanitize(v) for v in obj]
            return obj
        with open(_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(sanitize(cache), f, indent=2)
    except Exception as e:
        logger.warning(f"Failed to save experiment state: {e}")


def _map_langfuse_dataset_item(raw: dict, dataset_name: str) -> EvalDatasetItem:
    """Map a raw Langfuse dataset item dict to our response model."""
    return EvalDatasetItem(
        id=raw.get("id", ""),
        dataset_name=dataset_name,
        input=raw.get("input", {}),
        expected_output=raw.get("expected_output", raw.get("expectedOutput", {})),
        created_at=raw.get("createdAt"),
    )


def _langfuse_auth() -> tuple[str, str]:
    return (LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY)


def _matches_run(langfuse_name: str, run_name: str) -> bool:
    """Langfuse appends " - <timestamp>" to experiment run names."""
    return langfuse_name == run_name or langfuse_name.startswith(f"{run_name} - ")


async def _fetch_datasets(client: httpx.AsyncClient) -> list[dict]:
    resp = await client.get(
        f"{LANGFUSE_HOST}/api/public/datasets",
        params={"page": 1, "limit": 100},
        auth=_langfuse_auth(),
    )
    resp.raise_for_status()
    return resp.json().get("data", [])


async def _dataset_item_count(client: httpx.AsyncClient, dataset_name: str) -> int:
    resp = await client.get(
        f"{LANGFUSE_HOST}/api/public/dataset-items",
        params={"datasetName": dataset_name, "page": 1, "limit": 1},
        auth=_langfuse_auth(),
    )
    if resp.status_code != 200:
        return 0
    return resp.json().get("meta", {}).get("totalItems", 0)


async def _fetch_experiments(client: httpx.AsyncClient) -> list[dict]:
    """All experiment runs, newest first."""
    rows, _ = await fetch_pages(
        client,
        f"{LANGFUSE_HOST}/api/public/experiments",
        {"fromStartTime": SINCE_FOREVER, "fields": "core"},
        _langfuse_auth(),
        page_size=50,
    )
    return sorted(rows, key=lambda e: e.get("startTime") or "", reverse=True)


async def _fetch_experiment_items(client: httpx.AsyncClient, experiment_id: str) -> list[dict]:
    rows, _ = await fetch_pages(
        client,
        f"{LANGFUSE_HOST}/api/public/experiment-items",
        {"fromStartTime": SINCE_FOREVER, "experimentId": experiment_id, "fields": "core,io,scores"},
        _langfuse_auth(),
        page_size=50,
    )
    return sorted(rows, key=lambda i: i.get("startTime") or "")


def _map_experiment_item(raw: dict) -> dict:
    """Map a Langfuse experiment item to the per-item score row of the admin UI."""
    def field(value, key: str, *aliases: str) -> str:
        value = parse_io(value)
        if isinstance(value, dict):
            return next((value[k] for k in (key, *aliases) if value.get(k)), "")
        return value or ""

    scores = {}
    for score in raw.get("scores") or []:
        name, value = score.get("name"), score.get("value")
        if name and isinstance(value, (int, float)):
            scores[name] = round(float(value), 4)

    return {
        "input": {"question": field(raw.get("input"), "question", "query")},
        "output": {"answer": field(raw.get("output"), "answer", "response")},
        "expected_output": {"expected_answer": field(raw.get("expectedOutput"), "expected_answer")},
        "scores": scores,
        "trace_id": raw.get("traceId", ""),
    }


def _write_state(state: dict) -> None:
    try:
        with open(_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
    except OSError as e:
        logger.warning(f"Failed to save experiment state: {e}")


# ---------------------------------------------------------------------------
# GET / — List experiments
# ---------------------------------------------------------------------------


@router.get("/")
async def list_experiments(
    limit: int = 50,
    offset: int = 0,
    current_user: User = Depends(require_admin),
):
    """Return a paginated list of evaluation experiments.

    Merges Langfuse experiments with local experiment state tracking
    to show running/started status and per-metric scores when completed.
    """
    if limit < 1 or limit > 200:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="limit must be between 1 and 200",
        )
    if offset < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="offset must be >= 0",
        )

    if not LANGFUSE_ENABLED:
        return {"items": [], "total": 0}

    start = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            dataset_names = {d.get("id"): d.get("name", "") for d in await _fetch_datasets(client)}
            item_counts = {name: await _dataset_item_count(client, name) for name in dataset_names.values()}
            experiments = await _fetch_experiments(client)

            merged = []
            matched_ids = set()

            for run_name, state in _load_state().items():
                ds_name = state.get("dataset_name", "")
                experiment = next(
                    (
                        e for e in experiments
                        if e.get("id") not in matched_ids
                        and _matches_run(e.get("name", ""), run_name)
                        and dataset_names.get(e.get("datasetId"), ds_name) == ds_name
                    ),
                    None,
                )
                if experiment:
                    matched_ids.add(experiment.get("id"))
                run_status = state.get("status", "completed")
                completed_at = state.get("completed_at")
                if experiment and run_status == "completed":
                    completed_at = experiment.get("endTime") or completed_at

                merged.append({
                    "id": experiment.get("id") if experiment else run_name,
                    "name": experiment.get("name") if experiment else run_name,
                    "dataset_name": ds_name,
                    "status": run_status,
                    "metric_scores": state.get("metric_scores"),
                    "total_items": item_counts.get(ds_name, 0),
                    "started_at": experiment.get("startTime") if experiment else state.get("started_at"),
                    "completed_at": completed_at,
                })

            # Experiments that were not started through this API
            for experiment in experiments:
                if experiment.get("id") not in matched_ids:
                    merged.append({
                        "id": experiment.get("id", ""),
                        "name": experiment.get("name", ""),
                        "dataset_name": dataset_names.get(experiment.get("datasetId"), ""),
                        "status": "completed",
                        "metric_scores": None,
                        "total_items": experiment.get("itemCount", 0),
                        "started_at": experiment.get("startTime"),
                        "completed_at": experiment.get("endTime"),
                    })

            # Sort by started_at descending
            merged.sort(key=lambda r: r.get("started_at") or "", reverse=True)

            # Paginate
            total_items = len(merged)
            paginated = merged[offset:offset + limit]

            # Map to response model
            items = []
            for entry in paginated:
                items.append(EvalExperimentItem(
                    id=entry["id"],
                    name=entry["name"],
                    dataset_name=entry["dataset_name"],
                    status=entry["status"],
                    avg_score=None,
                    metric_scores=entry["metric_scores"],
                    total_items=entry["total_items"],
                    started_at=entry["started_at"],
                    completed_at=entry["completed_at"],
                ))

            latency_ms = int((time.monotonic() - start) * 1000)

            logger.info(
                "Langfuse eval experiments fetched successfully",
                extra={
                    "event": "admin_eval_experiments",
                    "user_id": str(current_user.id),
                    "langfuse_host": LANGFUSE_HOST,
                    "latency_ms": latency_ms,
                    "total": total_items,
                    "returned": len(items),
                },
            )

            return {"items": [i.model_dump() for i in items], "total": total_items}

    except httpx.TimeoutException:
        logger.error(
            "Langfuse eval experiments: request timed out",
            extra={
                "event": "admin_eval_experiments",
                "user_id": str(current_user.id),
                "langfuse_host": LANGFUSE_HOST,
                "error_type": "timeout",
            },
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Langfuse request timed out",
        )
    except httpx.HTTPStatusError as e:
        logger.error(
            "Langfuse eval experiments: HTTP error",
            extra={
                "event": "admin_eval_experiments",
                "user_id": str(current_user.id),
                "langfuse_host": LANGFUSE_HOST,
                "error_type": "http_error",
                "status_code": e.response.status_code,
                "error_message": str(e),
            },
        )
        if e.response.status_code == 404:
            logger.info(
                "Langfuse eval experiments: no experiments yet, returning empty",
                extra={
                    "event": "admin_eval_experiments",
                    "user_id": str(current_user.id),
                    "total": 0,
                },
            )
            return {"items": [], "total": 0}
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Langfuse API error",
        )
    except httpx.RequestError as e:
        logger.error(
            "Langfuse eval experiments: request failed",
            extra={
                "event": "admin_eval_experiments",
                "user_id": str(current_user.id),
                "langfuse_host": LANGFUSE_HOST,
                "error_type": "request_error",
                "error_message": str(e),
            },
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Langfuse unreachable",
        )


# ---------------------------------------------------------------------------
# GET /datasets — List datasets
# ---------------------------------------------------------------------------


@router.get("/datasets")
async def list_datasets(
    limit: int = 50,
    offset: int = 0,
    current_user: User = Depends(require_admin),
):
    """Return a paginated list of evaluation datasets from Langfuse."""
    if limit < 1 or limit > 200 or offset < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="limit must be between 1 and 200 and offset >= 0",
        )

    if not LANGFUSE_ENABLED:
        return {"items": [], "total": 0}

    start = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{LANGFUSE_HOST}/api/public/datasets",
                params={"page": 1, "limit": 100},
                auth=(LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY),
            )
            resp.raise_for_status()
            data = resp.json()
            raw_datasets = data.get("data", [])

            items = []
            for ds in raw_datasets:
                items.append({
                    "name": ds.get("name", ""),
                    "description": ds.get("description"),
                })

            total = len(items)
            paginated = items[offset:offset + limit]

            latency_ms = int((time.monotonic() - start) * 1000)

            logger.info(
                "Langfuse eval datasets fetched successfully",
                extra={
                    "event": "admin_eval_datasets",
                    "user_id": str(current_user.id),
                    "langfuse_host": LANGFUSE_HOST,
                    "latency_ms": latency_ms,
                    "total": total,
                    "returned": len(paginated),
                },
            )

            return {"items": paginated, "total": total}

    except httpx.TimeoutException:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Langfuse request timed out")
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            return {"items": [], "total": 0}
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Langfuse API error")
    except httpx.RequestError:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Langfuse unreachable")


# ---------------------------------------------------------------------------
# GET /datasets/{name} — Get dataset detail
# ---------------------------------------------------------------------------


@router.get("/datasets/{dataset_name}")
async def get_dataset_detail(
    dataset_name: str,
    limit: int = 200,
    offset: int = 0,
    current_user: User = Depends(require_admin),
):
    """Return detail for a specific dataset including its items."""
    if not LANGFUSE_ENABLED:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Langfuse not configured")

    start = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{LANGFUSE_HOST}/api/public/datasets/{dataset_name}",
                auth=(LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY),
            )
            resp.raise_for_status()
            data = resp.json()

            raw_items = data.get("items", [])
            total_items = len(raw_items)
            paginated_items = raw_items[offset:offset + limit]

            items = [
                _map_langfuse_dataset_item(item, dataset_name) for item in paginated_items
            ]

            latency_ms = int((time.monotonic() - start) * 1000)

            logger.info(
                "Langfuse eval dataset detail fetched",
                extra={
                    "event": "admin_eval_dataset_detail",
                    "user_id": str(current_user.id),
                    "dataset_name": dataset_name,
                    "latency_ms": latency_ms,
                    "total": total_items,
                    "returned": len(items),
                },
            )

            return {
                "name": data.get("name", dataset_name),
                "description": data.get("description"),
                "items": [i.model_dump() for i in items],
                "total_items": total_items,
            }

    except httpx.TimeoutException:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Langfuse request timed out")
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Dataset '{dataset_name}' not found")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Langfuse API error")
    except httpx.RequestError:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Langfuse unreachable")


# ---------------------------------------------------------------------------
# POST /run — Run evaluation experiment
# ---------------------------------------------------------------------------


@router.post("/run", response_model=EvalRunResponse)
async def run_evaluation(
    body: EvalRunRequest,
    current_user: User = Depends(require_admin),
):
    """Run a RAGAS evaluation experiment in background."""
    if not body.experiment_name or not body.experiment_name.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="experiment_name must not be empty")

    if not LANGFUSE_ENABLED:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Langfuse not configured")

    run_name = body.experiment_name.strip()

    # Save initial state
    _save_state(run_name, {
        "status": "running",
        "dataset_name": body.dataset_name,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
        "completed_at": None,
        "metric_scores": None,
    })

    start = time.monotonic()
    try:
        import threading

        def run_eval_background():
            """Run RAGAS evaluation in background thread."""
            try:
                from src.eval.ragas_experiment import run_ragas_experiment
                result = run_ragas_experiment(
                    dataset_name=body.dataset_name,
                    experiment_name=run_name,
                    num_cases=200,
                    max_concurrency=body.max_concurrency,
                )
                latency_ms = int((time.monotonic() - start) * 1000)

                # Save completed state with per-metric scores
                # Preserve original started_at from existing state
                existing = _load_state().get(run_name, {})
                original_started = existing.get("started_at") or time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
                avg_scores = result.get("avg_scores", {})
                _save_state(run_name, {
                    "status": "completed",
                    "dataset_name": body.dataset_name,
                    "started_at": original_started,
                    "completed_at": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
                    "metric_scores": avg_scores,
                })

                logger.info(
                    "Background evaluation completed",
                    extra={
                        "event": "admin_eval_run_completed",
                        "experiment_name": run_name,
                        "dataset_name": body.dataset_name,
                        "total_cases": result.get("total_cases"),
                        "latency_ms": latency_ms,
                        "metric_scores": avg_scores,
                    },
                )
            except Exception as e:
                existing = _load_state().get(run_name, {})
                original_started = existing.get("started_at") or time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
                _save_state(run_name, {
                    "status": "failed",
                    "dataset_name": body.dataset_name,
                    "started_at": original_started,
                    "completed_at": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
                    "metric_scores": None,
                    "error": str(e),
                })
                logger.error(
                    "Background evaluation failed",
                    extra={
                        "event": "admin_eval_run_failed",
                        "experiment_name": run_name,
                        "error_type": type(e).__name__,
                        "error_message": str(e),
                    },
                )

        thread = threading.Thread(target=run_eval_background, daemon=True)
        thread.start()

        logger.info(
            "Evaluation experiment started (background)",
            extra={
                "event": "admin_eval_run",
                "user_id": str(current_user.id),
                "experiment_name": run_name,
                "dataset_name": body.dataset_name,
            },
        )

        return EvalRunResponse(
            experiment_id=run_name,
            status="started",
            dataset_name=body.dataset_name,
        )

    except RuntimeError as e:
        logger.error(
            "Langfuse eval run: runtime error",
            extra={
                "event": "admin_eval_run",
                "user_id": str(current_user.id),
                "experiment_name": body.experiment_name,
                "error_type": "runtime_error",
                "error_message": str(e),
            },
        )
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e))


# ---------------------------------------------------------------------------
# DELETE /datasets/{name}/runs/{run_name} — Delete a dataset run
# ---------------------------------------------------------------------------


@router.delete("/datasets/{dataset_name}/runs/{run_name}")
async def delete_dataset_run(
    dataset_name: str,
    run_name: str,
    current_user: User = Depends(require_admin),
):
    """Delete a dataset run (experiment) from Langfuse and local state.

    Langfuse has no "delete run" call: removing the traces of its items removes it.
    """
    if not LANGFUSE_ENABLED:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Langfuse not configured")

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            dataset_ids = {d.get("name"): d.get("id") for d in await _fetch_datasets(client)}
            dataset_id = dataset_ids.get(dataset_name)
            trace_ids: list[str] = []
            if dataset_id:
                for experiment in await _fetch_experiments(client):
                    if experiment.get("datasetId") == dataset_id and _matches_run(experiment.get("name", ""), run_name):
                        items = await _fetch_experiment_items(client, experiment["id"])
                        trace_ids.extend(item["traceId"] for item in items if item.get("traceId"))
            if trace_ids:
                resp = await client.request(
                    "DELETE",
                    f"{LANGFUSE_HOST}/api/public/traces",
                    json={"traceIds": trace_ids},
                    auth=_langfuse_auth(),
                )
                resp.raise_for_status()

        # Remove from local state (keys lack the timestamp Langfuse appends)
        state = {
            name: value for name, value in _load_state().items()
            if not (value.get("dataset_name") == dataset_name and _matches_run(run_name, name))
        }
        _write_state(state)

        return {"status": "deleted", "dataset_name": dataset_name, "run_name": run_name}

    except httpx.HTTPStatusError:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Langfuse API error")
    except httpx.RequestError:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Langfuse unreachable")


# ---------------------------------------------------------------------------
# DELETE /datasets/{name} — Delete a dataset
# ---------------------------------------------------------------------------


@router.delete("/datasets/{dataset_name}")
async def delete_dataset(
    dataset_name: str,
    current_user: User = Depends(require_admin),
):
    """Datasets cannot be deleted through the Langfuse public API."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="The Langfuse public API cannot delete datasets. Delete it in the Langfuse UI.",
    )


# ---------------------------------------------------------------------------
# POST /generate-test-cases — Generate test cases
# ---------------------------------------------------------------------------


@router.post("/generate-test-cases", response_model=EvalGenerateTestCasesResponse)
async def generate_test_cases_endpoint(
    body: EvalGenerateTestCasesRequest,
    current_user: User = Depends(require_admin),
):
    """Generate synthetic test cases from Qdrant chunks."""
    from src.eval.ragas_testset_gen import generate_from_qdrant

    output_path = body.output_path or str(_STATE_DIR / "synthetic_test_cases.json")
    test_cases = generate_from_qdrant(num_cases=body.num_cases, output_path=output_path)

    return EvalGenerateTestCasesResponse(
        count=len(test_cases),
        output_path=output_path,
        status="completed",
    )


# ---------------------------------------------------------------------------
# POST /run-ragas — Run RAGAS evaluation experiment
# ---------------------------------------------------------------------------


@router.post("/run-ragas", response_model=EvalRunRagasResponse)
async def run_ragas_experiment_endpoint(
    body: EvalRunRagasRequest,
    current_user: User = Depends(require_admin),
):
    """Run a RAGAS evaluation experiment with Langfuse integration."""
    if not body.experiment_name or not body.experiment_name.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="experiment_name must not be empty")

    if not LANGFUSE_ENABLED:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Langfuse not configured")

    run_name = body.experiment_name.strip()

    # Save initial state
    _save_state(run_name, {
        "status": "running",
        "dataset_name": body.dataset_name,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
        "completed_at": None,
        "metric_scores": None,
    })

    start = time.monotonic()
    try:
        from src.eval.ragas_experiment import run_ragas_experiment as run_exp

        result = await asyncio.to_thread(
            run_exp,
            dataset_name=body.dataset_name,
            experiment_name=run_name,
            num_cases=body.num_cases,
            model=body.model,
            max_concurrency=body.max_concurrency,
        )

        latency_ms = int((time.monotonic() - start) * 1000)

        # Save completed state with per-metric scores
        avg_scores = result.get("avg_scores", {})
        _save_state(run_name, {
            "status": "completed",
            "dataset_name": body.dataset_name,
            "started_at": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
            "completed_at": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
            "metric_scores": avg_scores,
        })

        logger.info(
            "RAGAS experiment completed",
            extra={
                "event": "admin_eval_ragas",
                "user_id": str(current_user.id),
                "experiment_name": run_name,
                "dataset_name": body.dataset_name,
                "total_cases": result.get("total_cases"),
                "latency_ms": latency_ms,
                "metric_scores": avg_scores,
            },
        )

        return EvalRunRagasResponse(
            experiment_id=result.get("experiment_id", run_name),
            experiment_name=run_name,
            dataset_name=body.dataset_name,
            status=result.get("status", "completed"),
            total_cases=result.get("total_cases", 0),
            model=body.model,
        )

    except RuntimeError as e:
        _save_state(run_name, {
            "status": "failed",
            "dataset_name": body.dataset_name,
            "started_at": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
            "completed_at": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
            "metric_scores": None,
            "error": str(e),
        })
        logger.error(
            "RAGAS experiment: runtime error",
            extra={
                "event": "admin_eval_ragas",
                "user_id": str(current_user.id),
                "experiment_name": body.experiment_name,
                "error_type": "runtime_error",
                "error_message": str(e),
            },
        )
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e))


# ---------------------------------------------------------------------------
# GET /{experiment_id} — Get experiment detail with per-item scores
# MUST be last to avoid catching /datasets, /run, etc.
# ---------------------------------------------------------------------------


@router.get("/{experiment_id}")
async def get_experiment_detail(
    experiment_id: str,
    current_user: User = Depends(require_admin),
):
    """Return full detail for a specific experiment including per-item scores."""
    if not LANGFUSE_ENABLED:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Langfuse not configured")

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            local_state = _load_state()
            experiments = await _fetch_experiments(client)
            experiment = next(
                (e for e in experiments if experiment_id in (e.get("id"), e.get("name"))), None
            ) or next((e for e in experiments if _matches_run(e.get("name", ""), experiment_id)), None)

            wanted = experiment.get("name", "") if experiment else experiment_id
            state_name = next((name for name in local_state if _matches_run(wanted, name)), None)
            exp_state = local_state.get(state_name) if state_name else None

            if not experiment and not exp_state:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Experiment '{experiment_id}' not found")

            # A local run that is still going may not have reached Langfuse yet.
            if not experiment:
                experiment = next((e for e in experiments if _matches_run(e.get("name", ""), state_name)), None)

            exp_state = exp_state or {}
            dataset_name = exp_state.get("dataset_name", "")
            if not dataset_name:
                names = {d.get("id"): d.get("name", "") for d in await _fetch_datasets(client)}
                dataset_name = names.get(experiment.get("datasetId"), "")

            item_scores = []
            if experiment:
                item_scores = [_map_experiment_item(i) for i in await _fetch_experiment_items(client, experiment["id"])]
            total_items = len(item_scores) or await _dataset_item_count(client, dataset_name)

            metric_scores = exp_state.get("metric_scores")
            if metric_scores:
                values = [v for v in metric_scores.values() if isinstance(v, (int, float))]
            else:
                values = [v for item in item_scores for v in item["scores"].values()]
            avg_score = round(sum(values) / len(values), 4) if values else None

            name = state_name or experiment.get("name", experiment_id)
            return {
                "id": experiment.get("id") if experiment else name,
                "name": name,
                "dataset_name": dataset_name,
                "status": exp_state.get("status", "completed"),
                "avg_score": avg_score,
                "total_items": total_items,
                "started_at": exp_state.get("started_at") or (experiment or {}).get("startTime"),
                "completed_at": exp_state.get("completed_at") if exp_state else experiment.get("endTime"),
                "item_scores": item_scores,
            }

    except HTTPException:
        raise
    except httpx.TimeoutException:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Langfuse request timed out")
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Experiment '{experiment_id}' not found")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Langfuse API error")
    except httpx.RequestError:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Langfuse unreachable")
