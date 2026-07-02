"""
MTwinz Crop Advisor - RAG Backend
Stack: FastAPI + MySQL + ChromaDB + LangChain + Groq (text + vision)
"""

import os
import uuid
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, UploadFile, File, HTTPException, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

from rag.pipeline import CropRAGPipeline
from db.mysql_client import MySQLClient

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

# Startup / shutdown

rag: CropRAGPipeline = None  # type: ignore
db: MySQLClient = None        # type: ignore


@asynccontextmanager
async def lifespan(app: FastAPI):
    global rag, db
    print("Initialising MySQL client ...")
    db = MySQLClient(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", 3306)),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "crop_advisor"),
    )
    print("Initialising RAG pipeline ...")
    rag = CropRAGPipeline(db_client=db)
    await rag.initialise()
    print("Ready.")
    yield
    db.close()


app = FastAPI(title="MTwinz Crop Advisor API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# Schemas

class QueryRequest(BaseModel):
    question: str
    session_id: Optional[str] = None


class QueryResponse(BaseModel):
    answer: str
    session_id: str
    sources: list[str] = []


class IngestResponse(BaseModel):
    message: str
    chunks_added: int


class AnalyzeResponse(BaseModel):
    plant: str
    disease: str
    confidence: str
    symptoms: str
    treatment: str
    sources: list[str] = []


# Routes

@app.get("/health")
async def health():
    return {"status": "ok", "vector_store_docs": rag.doc_count()}


@app.post("/ask", response_model=QueryResponse)
async def ask(req: QueryRequest):
    session_id = req.session_id or str(uuid.uuid4())
    try:
        result = await rag.query(req.question, session_id=session_id)
        db.save_chat(session_id, "user", req.question)
        db.save_chat(session_id, "assistant", result["answer"])
        return QueryResponse(
            answer=result["answer"],
            session_id=session_id,
            sources=result.get("sources", []),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze_leaf(
    file: UploadFile = File(...),
    session_id: str = Form(default=""),
):
    """Upload a leaf image, get plant disease diagnosis + treatment."""
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File must be an image (JPEG or PNG)")

    image_bytes = await file.read()

    if len(image_bytes) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image too large (max 5MB)")

    try:
        result = await rag.analyze_leaf_image(image_bytes, mime_type=file.content_type)

        # Save diagnosis to chat history so follow-ups have context
        if session_id:
            user_msg = "[Uploaded a leaf image for diagnosis]"
            assistant_msg = (
                f"Diagnosis: {result['plant']} affected by {result['disease']} "
                f"(confidence: {result['confidence']}). "
                f"Symptoms: {result['symptoms']}. "
                f"Treatment: {result['treatment']}"
            )
            db.save_chat(session_id, "user", user_msg)
            db.save_chat(session_id, "assistant", assistant_msg)

        return AnalyzeResponse(
            plant=result["plant"],
            disease=result["disease"],
            confidence=result["confidence"],
            symptoms=result["symptoms"],
            treatment=result["treatment"],
            sources=result["sources"],
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")


@app.get("/history/{session_id}")
async def get_history(session_id: str):
    messages = db.get_chat_history(session_id)
    return {"session_id": session_id, "messages": messages}


@app.get("/crops")
async def list_crops():
    rows = db.fetch_all("SELECT DISTINCT crop FROM crops ORDER BY crop")
    return {"crops": [r["crop"] for r in rows]}
