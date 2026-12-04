"""Evaluation API router — proxies Langfuse dataset/experiment/score APIs through admin auth."""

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
from src.db.models import User
from src.db.schemas import (
    EvalDatasetItem,
    EvalDatasetResponse,
    EvalExperimentDetail,
    EvalExperimentItem,
    EvalExperimentScoreItem,
    EvalGenerateTestCasesRequest,
    EvalGenerateTestCasesResponse,
    EvalRunRagasRequest,
    EvalRunRagasResponse,
    EvalRunRequest,
    EvalRunResponse,
    EvalScoreItem,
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


def _map_langfuse_score(raw: dict) -> EvalScoreItem:
    """Map a raw Langfuse score dict to our response model."""
    return EvalScoreItem(
        trace_id=raw.get("traceId", raw.get("observationId", "")),
        name=raw.get("name", ""),
        value=float(raw.get("value", 0)),
        comment=raw.get("comment"),
        source=raw.get("source"),
    )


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

    Merges Langfuse dataset runs with local experiment state tracking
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

    page = (offset // limit) + 1 if limit > 0 else 1

    start = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            # Fetch all datasets
            datasets_resp = await client.get(
                f"{LANGFUSE_HOST}/api/public/datasets",
                params={"page": 1, "limit": 100},
                auth=(LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY),
            )
            datasets_resp.raise_for_status()
            datasets_data = datasets_resp.json()
            raw_datasets = datasets_data.get("data", [])

            # Collect runs from all datasets
            all_runs = []
            ds_item_counts = {}
            for ds in raw_datasets:
                ds_name = ds.get("name", "")
                if ds_name not in ds_item_counts:
                    ds_detail_resp = await client.get(
                        f"{LANGFUSE_HOST}/api/public/datasets/{ds_name}",
                        auth=(LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY),
                    )
                    if ds_detail_resp.status_code == 200:
                        ds_detail = ds_detail_resp.json()
                        ds_item_counts[ds_name] = len(ds_detail.get("items", []))
                    else:
                        ds_item_counts[ds_name] = 0

                runs_resp = await client.get(
                    f"{LANGFUSE_HOST}/api/public/datasets/{ds_name}/runs",
                    params={"page": 1, "limit": 100},
                    auth=(LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY),
                )
                if runs_resp.status_code == 200:
                    for run in runs_resp.json().get("data", []):
                        run["_dataset_name"] = ds_name
                        run["_item_count"] = ds_item_counts.get(ds_name, 0)
                        all_runs.append(run)

            # Load local experiment state
            local_state = _load_state()

            # Build run_name -> run mapping
            run_map = {r.get("name", ""): r for r in all_runs}

            # Merge: for each local state entry, find matching Langfuse run by prefix
            # (Langfuse appends " - <timestamp>" to run names)
            merged = []
            matched_run_names = set()

            for run_name, state in local_state.items():
                # Find matching Langfuse run by prefix
                langfuse_run = None
                for lf_name, lf_run in run_map.items():
                    if lf_name.startswith(run_name):
                        langfuse_run = lf_run
                        matched_run_names.add(lf_name)
                        break

                ds_name = state.get("dataset_name", "")
                item_count = ds_item_counts.get(ds_name, 0)

                run_id = langfuse_run.get("id", "") if langfuse_run else run_name
                started_at = langfuse_run.get("createdAt") if langfuse_run else state.get("started_at")
                completed_at = langfuse_run.get("updatedAt") if langfuse_run else state.get("completed_at")

                merged.append({
                    "id": run_id,
                    "name": langfuse_run.get("name", run_name) if langfuse_run else run_name,
                    "dataset_name": ds_name,
                    "status": state.get("status", "completed"),
                    "metric_scores": state.get("metric_scores"),
                    "total_items": item_count,
                    "started_at": started_at,
                    "completed_at": completed_at,
                })

            # Add remaining Langfuse runs not matched to local state
            for run in all_runs:
                run_name = run.get("name", "")
                if run_name not in matched_run_names:
                    ds_name = run.get("_dataset_name") or run.get("datasetName", "")
                    merged.append({
                        "id": run.get("id", ""),
                        "name": run_name,
                        "dataset_name": ds_name,
                        "status": "completed",
                        "metric_scores": None,
                        "total_items": run.get("_item_count", 0),
                        "started_at": run.get("createdAt"),
                        "completed_at": run.get("updatedAt"),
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
    """Delete a dataset run (experiment) from Langfuse and local state."""
    if not LANGFUSE_ENABLED:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Langfuse not configured")

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.delete(
                f"{LANGFUSE_HOST}/api/public/datasets/{dataset_name}/runs/{run_name}",
                auth=(LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY),
            )
            if resp.status_code not in (200, 204, 404):
                resp.raise_for_status()

        # Remove from local state
        state = _load_state()
        state.pop(run_name, None)
        try:
            with open(_STATE_FILE, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2)
        except Exception:
            pass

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
    """Delete a dataset and all its runs from Langfuse."""
    if not LANGFUSE_ENABLED:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Langfuse not configured")

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.delete(
                f"{LANGFUSE_HOST}/api/public/datasets/{dataset_name}",
                auth=(LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY),
            )
            if resp.status_code not in (200, 204, 404):
                resp.raise_for_status()

        # Remove related local state entries
        state = _load_state()
        state = {k: v for k, v in state.items() if v.get("dataset_name") != dataset_name}
        try:
            with open(_STATE_FILE, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2)
        except Exception:
            pass

        return {"status": "deleted", "dataset_name": dataset_name}

    except httpx.HTTPStatusError:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Langfuse API error")
    except httpx.RequestError:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Langfuse unreachable")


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

        result = run_exp(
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

    start = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            local_state = _load_state()
            exp_state = None
            exp_name = experiment_id

            if exp_name in local_state:
                exp_state = local_state[exp_name]
            else:
                for name, state in local_state.items():
                    if name.startswith(exp_name) or exp_name.startswith(name):
                        exp_state = state
                        exp_name = name
                        break

            if not exp_state:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Experiment '{experiment_id}' not found")

            dataset_name = exp_state.get("dataset_name", "")
            exp_status = exp_state.get("status", "completed")
            metric_scores = exp_state.get("metric_scores")

            ds_resp = await client.get(
                f"{LANGFUSE_HOST}/api/public/datasets/{dataset_name}",
                auth=(LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY),
            )
            ds_resp.raise_for_status()
            ds_data = ds_resp.json()
            ds_items = ds_data.get("items", [])

            run_created = exp_state.get("started_at", "")
            runs_resp = await client.get(
                f"{LANGFUSE_HOST}/api/public/datasets/{dataset_name}/runs",
                params={"page": 1, "limit": 100},
                auth=(LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY),
            )
            if runs_resp.status_code == 200:
                runs_data = runs_resp.json()
                for run in runs_data.get("data", []):
                    run_name = run.get("name", "")
                    if run_name.startswith(exp_name) or exp_name.startswith(run_name.split(" - ")[0]):
                        run_created = run.get("createdAt", exp_state.get("started_at", ""))
                        break

            scores_resp = await client.get(
                f"{LANGFUSE_HOST}/api/public/scores",
                params={"limit": 100},
                auth=(LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY),
            )
            all_scores = []
            if scores_resp.status_code == 200:
                all_scores = scores_resp.json().get("data", [])

            exp_scores = []
            try:
                from datetime import datetime, timedelta
                start_dt = datetime.fromisoformat(run_created.replace("Z", "+00:00"))
                end_dt = start_dt + timedelta(hours=1)
                end_str = end_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
            except Exception:
                end_str = "9999"

            for s in all_scores:
                score_time = s.get("createdAt", "")
                if run_created <= score_time <= end_str:
                    exp_scores.append(s)

            trace_scores: dict[str, list[dict]] = {}
            for s in exp_scores:
                trace_id = s.get("traceId", "")
                if trace_id:
                    trace_scores.setdefault(trace_id, []).append(s)

            item_scores = []
            trace_list = sorted(trace_scores.values(), key=lambda scores: scores[0].get("createdAt", ""))

            for idx, ds_item in enumerate(ds_items):
                question = ds_item.get("input", {}).get("question", ds_item.get("input", {}).get("query", ""))
                expected = ds_item.get("expected_output", {}).get("expected_answer", "")

                item_trace_scores = trace_list[idx] if idx < len(trace_list) else []
                scores_dict = {}
                for s in item_trace_scores:
                    name = s.get("name", "")
                    value = s.get("value")
                    if name and value is not None:
                        try:
                            scores_dict[name] = round(float(value), 4)
                        except (ValueError, TypeError):
                            pass

                actual_answer = ""
                if item_trace_scores:
                    trace_id = item_trace_scores[0].get("traceId", "")
                    if trace_id:
                        try:
                            trace_resp = await client.get(
                                f"{LANGFUSE_HOST}/api/public/traces/{trace_id}",
                                auth=(LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY),
                            )
                            if trace_resp.status_code == 200:
                                trace_data = trace_resp.json()
                                output = trace_data.get("output", {})
                                if isinstance(output, dict):
                                    actual_answer = output.get("answer", output.get("response", ""))
                                elif isinstance(output, str):
                                    actual_answer = output
                        except Exception:
                            pass

                item_scores.append({
                    "input": {"question": question},
                    "output": {"answer": actual_answer},
                    "expected_output": {"expected_answer": expected},
                    "scores": scores_dict,
                    "trace_id": item_trace_scores[0].get("traceId", "") if item_trace_scores else "",
                })

            avg_score = None
            if metric_scores:
                vals = [v for v in metric_scores.values() if isinstance(v, (int, float))]
                if vals:
                    avg_score = round(sum(vals) / len(vals), 4)

            latency_ms = int((time.monotonic() - start) * 1000)

            return {
                "id": exp_name,
                "name": exp_name,
                "dataset_name": dataset_name,
                "status": exp_status,
                "avg_score": avg_score,
                "total_items": len(ds_items),
                "started_at": exp_state.get("started_at"),
                "completed_at": exp_state.get("completed_at"),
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
