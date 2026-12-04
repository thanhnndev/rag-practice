import uvicorn
import os
import subprocess
import sys
import time
import logging
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
from contextlib import asynccontextmanager
from pydantic import BaseModel
from src.agent.agent import create_agent, run_agent_loop
from src.core.config import FASTAPI_HOST, get_db_url, GRAPHRAG_ENABLED
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def _wait_for_db(engine, max_attempts: int = 20, sleep_seconds: float = 2.0) -> bool:
    """Wait for Postgres to accept connections (common on container cold start)."""
    for attempt in range(1, max_attempts + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return True
        except OperationalError as e:
            logger.warning(
                "Database not ready (attempt %s/%s): %s",
                attempt,
                max_attempts,
                e,
            )
            time.sleep(sleep_seconds)
    return False

def check_and_init_db():
    DB_URL = get_db_url()
    try:
        engine = create_engine(
            DB_URL,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 3},
        )

        if not _wait_for_db(engine):
            logger.error("Database is not reachable after retries; skipping initialization.")
            engine.dispose()
            return

        # Step 1: Khởi tạo các bảng hệ thống (Users, Sessions, Audit)
        from src.db.models import init_db
        init_db(engine)
        logger.info("✅ Các bảng hệ thống (Users, Sessions, Audit) đã sẵn sàng.")

        # Step 2: Kiểm tra dữ liệu pháp luật (vbpl_db)
        with engine.connect() as conn:
            sql = "SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'vbpl_db')"
            table_exists = conn.execute(text(sql)).scalar()

            if not table_exists:
                logger.info("❌ Bảng dữ liệu pháp luật 'vbpl_db' chưa tồn tại! Đang chạy setup_clean_db ...")
                subprocess.run([sys.executable, "-m", "src.ingest.setup_clean_db"], check=True)
                logger.info("✅ Dữ liệu pháp luật đã sẵn sàng!")
            else:
                logger.info("✅ Bảng dữ liệu pháp luật 'vbpl_db' đã có sẵn. Không cần crawl lại.")
    except Exception as e:
        logger.error(f"Lỗi kiểm tra Database: {e}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    from src.core.observability import init_observability
    init_observability()
    check_and_init_db()
    yield


app = FastAPI(
    title="Vietnamese Legal Assistant API",
    description="Professional Legal RAG Agent API",
    version="1.0.0",
    lifespan=lifespan
)

# Initialize Agent
agent_client = create_agent()
logger.info("Agent client initialized successfully.")

class ChatRequest(BaseModel):
    query: str
    max_turns: int = 3
    history: list[dict] = []

class ChatResponse(BaseModel):
    response: str

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Conditionally include GraphRAG API endpoints if enabled
if GRAPHRAG_ENABLED:
    from src.api.graphrag_endpoint import router as graphrag_router
    app.include_router(graphrag_router)
    logger.info("✅ GraphRAG API endpoints mounted")
else:
    logger.info("ℹ️ GraphRAG is disabled, skipping API endpoints")

@app.get("/")
def read_root():
    # Phục vụ trang dashboard chính thức
    return FileResponse("static/index.html")

@app.post("/chat/stream")
async def chat_stream_endpoint(request: ChatRequest):
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")
    
    def event_generator():
        try:
            for chunk in agent_client.run_stream(request.query, history=request.history, max_turns=request.max_turns):
                yield chunk
        except Exception as e:
            logger.error(f"Streaming error: {e}")
            yield f"Error: {str(e)}"

    return StreamingResponse(event_generator(), media_type="text/plain")

@app.post("/chat", response_model=ChatResponse)
def chat_endpoint(request: ChatRequest):
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")
        
    try:
        answer = run_agent_loop(agent_client, request.query, history=request.history, max_turns=request.max_turns)
        return ChatResponse(response=answer)
    except Exception as e:
        logger.error(f"Error during agent execution: {e}")
        raise HTTPException(status_code=500, detail="An internal server error occurred while processing your request.")

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=int(FASTAPI_HOST), reload=True)
