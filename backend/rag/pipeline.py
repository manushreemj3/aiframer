"""
CropRAGPipeline
===============
Full RAG pipeline:
  1. MySQL    -> structured crop data (SQL filter for pH / humidity / temp / season)
  2. ChromaDB -> vector store for semantic search over crop rows + external docs
  3. Groq LLM (llama-3.3-70b)   -> answer generation from merged context
  4. Groq Vision (llama-4-scout) -> identify plant + disease from leaf image

Retrieval strategy (hybrid):
  * Parse structured conditions from the question -> SQL query for exact matches
  * Embed question -> semantic search in ChromaDB for related chunks
  * Merge, de-duplicate, rank -> build prompt context
  * LLM answers strictly from retrieved context

Vision strategy:
  * Image -> vision model returns plant + disease + confidence
  * Disease name -> RAG search in ChromaDB
  * Text LLM -> generate treatment plan from retrieved knowledge
"""



import io
import os
import re
import base64
import asyncio
import textwrap
from typing import Optional

import chromadb
from chromadb.config import Settings
from langchain_groq import ChatGroq
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_huggingface import HuggingFaceEmbeddings

try:
    import pdfplumber
    HAS_PDFPLUMBER = True
except ImportError:
    HAS_PDFPLUMBER = False

from db.mysql_client import MySQLClient


# Constants

EMBED_MODEL   = "sentence-transformers/all-MiniLM-L6-v2"
CHROMA_PATH   = os.getenv("CHROMA_PATH", "./chroma_store")
COLLECTION    = "crop_knowledge"
TOP_K         = 6
CHUNK_SIZE    = 400
VISION_MODEL  = "meta-llama/llama-4-scout-17b-16e-instruct"


# Helpers

def _chunk_text(text: str, size: int = CHUNK_SIZE) -> list[str]:
    chunks, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        chunks.append(text[start:end])
        start += size - 50
    return [c.strip() for c in chunks if c.strip()]


def _crop_row_to_text(row: dict) -> str:
    return (
        f"Crop: {row['crop']}. "
        f"Grows in soil pH {row['soil_ph_min']}-{row['soil_ph_max']}. "
        f"Soil type: {row['soil_type']}. "
        f"Humidity: {row['humidity_min']}-{row['humidity_max']}%. "
        f"Temperature: {row['temp_min_c']}-{row['temp_max_c']}C. "
        f"Rainfall: {row['rainfall_mm']} mm/year. "
        f"Season: {row['season']}. "
        f"Notes: {row.get('notes', '')}"
    )


# Condition extractors

def _extract_ph(q: str) -> tuple[float | None, float | None]:
    m = re.search(r'ph[^\d]*(\d+\.?\d*)\s*(?:to|-|and)\s*(\d+\.?\d*)', q, re.I)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.search(r'ph[^\d]*(\d+\.?\d*)', q, re.I)
    if m:
        v = float(m.group(1))
        return v - 0.3, v + 0.3
    return None, None


def _extract_humidity(q: str) -> float | None:
    m = re.search(r'(\d+\.?\d*)\s*%?\s*humidity', q, re.I)
    return float(m.group(1)) if m else None


def _extract_temp(q: str) -> float | None:
    m = re.search(r'(\d+\.?\d*)\s*\xb0?[cC](?:\s|$)', q)
    return float(m.group(1)) if m else None


def _extract_season(q: str) -> str | None:
    for s in ("kharif", "rabi", "annual", "summer", "winter", "monsoon"):
        if s in q.lower():
            return s.capitalize()
    return None


# Pipeline

class CropRAGPipeline:
    def __init__(self, db_client: MySQLClient):
        self.db = db_client
        self._embedder: HuggingFaceEmbeddings | None = None
        self._chroma_client: chromadb.Client | None = None
        self._collection: chromadb.Collection | None = None
        self._llm: ChatGroq | None = None
        self._vision_llm: ChatGroq | None = None

    async def initialise(self):
        loop = asyncio.get_event_loop()

        print("  Loading embedding model ...")
        self._embedder = await loop.run_in_executor(
            None,
            lambda: HuggingFaceEmbeddings(model_name=EMBED_MODEL),
        )

        print("  Connecting ChromaDB ...")
        self._chroma_client = chromadb.PersistentClient(
            path=CHROMA_PATH,
            settings=Settings(anonymized_telemetry=False),
        )
        self._collection = self._chroma_client.get_or_create_collection(
            name=COLLECTION,
            metadata={"hnsw:space": "cosine"},
        )

        print("  Seeding vector store from MySQL ...")
        await self._seed_from_mysql()

        print("  Initialising LLMs ...")
        self._llm = ChatGroq(
            model="llama-3.3-70b-versatile",
            api_key=os.getenv("GROQ_API_KEY"),
            temperature=0.2,
        )
        self._vision_llm = ChatGroq(
            model=VISION_MODEL,
            api_key=os.getenv("GROQ_API_KEY"),
            temperature=0.1,
        )

    async def _seed_from_mysql(self):
        loop = asyncio.get_event_loop()
        rows = self.db.get_all_crops_as_text()

        texts, ids, metas = [], [], []
        for row in rows:
            doc_id = f"mysql_crop_{row['crop'].lower().replace(' ', '_')}"
            texts.append(_crop_row_to_text(row))
            ids.append(doc_id)
            metas.append({"source": "mysql", "crop": row["crop"]})

        docs = self.db.get_all_documents()
        for doc in docs:
            for i, chunk in enumerate(_chunk_text(doc["content"])):
                texts.append(chunk)
                ids.append(f"doc_{doc['id']}_chunk_{i}")
                metas.append({"source": doc.get("source", "document"), "title": doc.get("title", "")})

        if not texts:
            return

        embeddings = await loop.run_in_executor(
            None, lambda: self._embedder.embed_documents(texts)
        )

        self._collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=texts,
            metadatas=metas,
        )
        print(f"  {len(texts)} chunks in vector store")

    # Document ingestion

    async def ingest_document(self, text: str, metadata: dict) -> int:
        loop = asyncio.get_event_loop()
        chunks = _chunk_text(text)
        base_id = f"doc_{metadata.get('doc_id', 'x')}"

        embeddings = await loop.run_in_executor(
            None, lambda: self._embedder.embed_documents(chunks)
        )
        ids    = [f"{base_id}_chunk_{i}" for i in range(len(chunks))]
        metas  = [metadata] * len(chunks)

        self._collection.upsert(ids=ids, embeddings=embeddings, documents=chunks, metadatas=metas)
        return len(chunks)

    def extract_pdf_text(self, content_bytes: bytes) -> str:
        if not HAS_PDFPLUMBER:
            raise RuntimeError("pdfplumber not installed. Run: pip install pdfplumber")
        with pdfplumber.open(io.BytesIO(content_bytes)) as pdf:
            return "\n".join(p.extract_text() or "" for p in pdf.pages)

    # Text query

    async def query(self, question: str, session_id: str = "") -> dict:
        loop = asyncio.get_event_loop()

        # 0. Pull recent chat history for this session
        history_messages = []
        if session_id:
            past = self.db.get_chat_history(session_id, limit=6)
            # past is newest-first; reverse to chronological order
            for row in reversed(past):
                if row["role"] == "user":
                    history_messages.append(HumanMessage(content=row["message"]))
                else:
                    history_messages.append(SystemMessage(content=f"Previous assistant reply: {row['message']}"))

        # 1. Extract structured conditions
        ph_min, ph_max   = _extract_ph(question)
        humidity         = _extract_humidity(question)
        temp             = _extract_temp(question)
        season           = _extract_season(question)

        sql_rows = self.db.query_crops_by_conditions(
            ph_min=ph_min, ph_max=ph_max,
            humidity=humidity, temp=temp, season=season,
        )

        # 2. Semantic search
        query_embedding = await loop.run_in_executor(
            None, lambda: self._embedder.embed_query(question)
        )
        chroma_results = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=TOP_K,
            include=["documents", "metadatas", "distances"],
        )

        sql_context = self._build_sql_context(sql_rows)
        rag_context = self._build_rag_context(chroma_results)
        sources     = self._extract_sources(chroma_results)

        # 3. Build messages: system prompt + history + current question
        system_prompt = self._build_system_prompt(sql_context, rag_context)
        messages = [SystemMessage(content=system_prompt)]
        messages.extend(history_messages)
        messages.append(HumanMessage(content=question))

        response = await loop.run_in_executor(
            None,
            lambda: self._llm.invoke(messages)
        )

        return {"answer": response.content, "sources": sources}

    # Vision analysis

    async def analyze_leaf_image(self, image_bytes: bytes, mime_type: str = "image/jpeg") -> dict:
        """
        Vision pipeline: image -> identify plant + disease -> RAG search -> treatment.
        """
        loop = asyncio.get_event_loop()

        # Step 1 - encode image to base64
        b64_image = base64.b64encode(image_bytes).decode("utf-8")
        data_url = f"data:{mime_type};base64,{b64_image}"

        # Step 2 - vision model identifies plant + disease
        vision_prompt = (
            "You are a plant pathology expert. Examine this leaf image carefully.\n\n"
            "Respond in EXACTLY this format with no extra text:\n"
            "PLANT: <plant name, or UNKNOWN if not a plant>\n"
            "DISEASE: <specific disease name, or HEALTHY if no disease, or UNCLEAR if cannot determine>\n"
            "CONFIDENCE: <HIGH | MEDIUM | LOW>\n"
            "VISIBLE_SYMPTOMS: <one short sentence describing visible symptoms>"
        )

        vision_message = HumanMessage(content=[
            {"type": "text", "text": vision_prompt},
            {"type": "image_url", "image_url": {"url": data_url}},
        ])

        vision_response = await loop.run_in_executor(
            None,
            lambda: self._vision_llm.invoke([vision_message])
        )

        diagnosis_raw = vision_response.content
        parsed = self._parse_vision_output(diagnosis_raw)

        # Step 3 - early exits
        if parsed["plant"] == "UNKNOWN":
            return {
                **parsed,
                "diagnosis_raw": diagnosis_raw,
                "treatment": "The image does not appear to show a plant leaf. Please upload a clear photo of a single leaf in good lighting.",
                "sources": [],
            }

        if parsed["disease"] in ("HEALTHY", "UNCLEAR"):
            msg = (
                "The leaf appears healthy - no visible signs of disease."
                if parsed["disease"] == "HEALTHY"
                else "The image is unclear. Try a closer, well-lit photo of the affected area."
            )
            return {
                **parsed,
                "diagnosis_raw": diagnosis_raw,
                "treatment": msg,
                "sources": [],
            }

        # Step 4 - RAG search using disease as query
        rag_query = f"{parsed['plant']} {parsed['disease']} treatment management"
        query_embedding = await loop.run_in_executor(
            None, lambda: self._embedder.embed_query(rag_query)
        )
        chroma_results = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=TOP_K,
            include=["documents", "metadatas", "distances"],
        )

        rag_context = self._build_rag_context(chroma_results)
        sources = self._extract_sources(chroma_results)

        # Step 5 - generate treatment using text LLM
        system_prompt = self._build_treatment_prompt(parsed, rag_context)
        treatment_response = await loop.run_in_executor(
            None,
            lambda: self._llm.invoke([
                SystemMessage(content=system_prompt),
                HumanMessage(content=f"What is the recommended treatment for {parsed['plant']} affected by {parsed['disease']}?"),
            ])
        )

        return {
            **parsed,
            "diagnosis_raw": diagnosis_raw,
            "treatment": treatment_response.content,
            "sources": sources,
        }

    def _parse_vision_output(self, raw: str) -> dict:
        out = {"plant": "UNKNOWN", "disease": "UNCLEAR", "confidence": "LOW", "symptoms": ""}
        for line in raw.strip().splitlines():
            if ":" not in line:
                continue
            key, _, val = line.partition(":")
            key = key.strip().upper()
            val = val.strip()
            if key == "PLANT":
                out["plant"] = val or "UNKNOWN"
            elif key == "DISEASE":
                out["disease"] = val or "UNCLEAR"
            elif key == "CONFIDENCE":
                out["confidence"] = val.upper() if val else "LOW"
            elif key == "VISIBLE_SYMPTOMS":
                out["symptoms"] = val
        return out

    # Context builders

    def _build_sql_context(self, rows: list[dict]) -> str:
        if not rows:
            return "No exact SQL matches for the given conditions."
        lines = []
        for r in rows:
            lines.append(
                f"- {r['crop']}: pH {r['soil_ph_min']}-{r['soil_ph_max']}, "
                f"soil={r['soil_type']}, humidity={r['humidity_min']}-{r['humidity_max']}%, "
                f"temp={r['temp_min_c']}-{r['temp_max_c']}C, "
                f"rainfall={r['rainfall_mm']}mm, season={r['season']}. {r.get('notes','')}"
            )
        return "\n".join(lines)

    def _build_rag_context(self, results: dict) -> str:
        docs = results.get("documents", [[]])[0]
        distances = results.get("distances", [[]])[0]
        if not docs:
            return "No semantic matches found."
        chunks = []
        for doc, dist in zip(docs, distances):
            score = round(1 - dist, 3)
            chunks.append(f"[similarity={score}] {doc}")
        return "\n\n".join(chunks)

    def _extract_sources(self, results: dict) -> list[str]:
        metas = results.get("metadatas", [[]])[0]
        sources = set()
        for m in metas:
            if m.get("title"):
                sources.add(m["title"])
            elif m.get("source"):
                sources.add(m["source"])
        return list(sources)

    def _build_system_prompt(self, sql_context: str, rag_context: str) -> str:
        return textwrap.dedent(f"""
            You are an expert crop advisor for Indian farmers.
            Answer ONLY using the structured data and retrieved knowledge provided below.
            Do NOT invent crops or conditions not mentioned in the context.

            Rules:
            - If conditions (pH, humidity, temperature, season) are given, only recommend crops matching those conditions from the SQL section.
            - Support your answer with extra detail from the RAG knowledge section.
            - If no crops match the exact conditions, say so clearly and suggest the closest alternatives.
            - Be concise: 3-5 sentences max. List matching crops in bold.
            - Always mention the key reason each crop fits (or doesn't fit).

            === STRUCTURED SQL DATA (exact matches) ===
            {sql_context}

            === SEMANTIC RAG KNOWLEDGE (related context) ===
            {rag_context}
        """).strip()

    def _build_treatment_prompt(self, parsed: dict, rag_context: str) -> str:
        return textwrap.dedent(f"""
            You are an expert plant pathologist advising Indian farmers.

            Vision diagnosis:
            - Plant: {parsed['plant']}
            - Disease: {parsed['disease']}
            - Confidence: {parsed['confidence']}
            - Visible symptoms: {parsed['symptoms']}

            Provide a clear, confident treatment plan based on standard agricultural
            practice for this disease. Use the retrieved knowledge below to enhance
            your recommendations when relevant.

            IMPORTANT:
            - Never mention what the knowledge base does or does not contain.
            - Never say "unfortunately" or "the retrieved knowledge does not".
            - Always provide concrete, actionable recommendations.
            - Speak as a confident expert giving direct advice.

            Structure your response as:
            1. Brief diagnosis confirmation
            2. Immediate actions (1-2 sentences)
            3. Organic treatment options (neem oil, compost tea, beneficial fungi, etc.)
            4. Chemical treatment options (broad fungicide/pesticide categories suitable for the disease)
            5. Prevention tips (1-2 sentences)

            Keep total response under 8 sentences. Be direct and farmer-friendly.

            === RETRIEVED KNOWLEDGE ===
            {rag_context}
        """).strip()

    def doc_count(self) -> int:
        if self._collection is None:
            return 0
        return self._collection.count()
