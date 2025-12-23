"""
FastAPI main application with endpoints for document management and chat
"""
import os
from typing import List, Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, UploadFile, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
import json

from app.database import get_db, init_db, close_db
from app.models import Document
from app.schemas import (
    DocumentResponse,
    ChatRequest,
    ChatResponse,
    LLMConfig,
    LLMConfigResponse,
    DriveSyncRequest,
    DriveSyncResponse,
    HealthCheck,
    ErrorResponse,
    DriveFileInfo
)
from app.ingestion import ingest_local_file, ingest_drive_file, drive_service
from app.rag_engine import rag_engine
from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    # Startup
    await init_db()
    os.makedirs(settings.upload_dir, exist_ok=True)
    print("✓ Database initialized")
    print("✓ Upload directory ready")
    print(f"✓ Embedding model: {settings.embedding_model}")
    print(f"✓ Default LLM: {settings.default_llm_provider}")

    yield

    # Shutdown
    await close_db()
    print("✓ Database connections closed")


# Create FastAPI app
app = FastAPI(
    title="OpenNoteRAG API",
    description="A production-ready RAG system for chatting with documents",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url, "http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Health Check
@app.get("/health", response_model=HealthCheck, tags=["System"])
async def health_check(db: AsyncSession = Depends(get_db)):
    """Check system health"""
    try:
        # Test database connection
        await db.execute(select(func.count(Document.id)))
        db_status = "connected"
    except Exception as e:
        db_status = f"error: {str(e)}"

    return {
        "status": "healthy",
        "database": db_status,
        "embedding_model": settings.embedding_model,
        "llm_provider": settings.default_llm_provider
    }


# Document Management Endpoints
@app.get("/api/documents", response_model=List[DocumentResponse], tags=["Documents"])
async def list_documents(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db)
):
    """List all documents"""
    result = await db.execute(
        select(Document)
        .order_by(Document.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    documents = result.scalars().all()
    return documents


@app.get("/api/documents/{document_id}", response_model=DocumentResponse, tags=["Documents"])
async def get_document(
    document_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Get a specific document"""
    result = await db.execute(
        select(Document).where(Document.id == document_id)
    )
    document = result.scalar_one_or_none()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@app.delete("/api/documents/{document_id}", tags=["Documents"])
async def delete_document(
    document_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Delete a document and its embeddings"""
    result = await db.execute(
        select(Document).where(Document.id == document_id)
    )
    document = result.scalar_one_or_none()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    # Delete file if exists
    if document.file_path and os.path.exists(document.file_path):
        os.remove(document.file_path)

    # Delete from database (cascades to embeddings)
    await db.delete(document)
    await db.commit()

    return {"message": "Document deleted successfully"}


@app.post("/api/upload", response_model=DocumentResponse, tags=["Documents"])
async def upload_document(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db)
):
    """Upload a PDF document for processing"""
    # Validate file type
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are supported"
        )

    # Validate file size
    content = await file.read()
    file_size = len(content)
    if file_size > settings.max_upload_size:
        raise HTTPException(
            status_code=400,
            detail=f"File size exceeds maximum allowed size of {settings.max_upload_size} bytes"
        )

    # Save file
    file_path = os.path.join(settings.upload_dir, file.filename)
    with open(file_path, "wb") as f:
        f.write(content)

    # Ingest document
    try:
        document = await ingest_local_file(
            db,
            filename=file.filename,
            file_path=file_path,
            file_size=file_size
        )
        return document
    except Exception as e:
        # Clean up file on error
        if os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(status_code=500, detail=str(e))


# Google Drive Endpoints
@app.get("/api/drive/files", response_model=List[DriveFileInfo], tags=["Google Drive"])
async def list_drive_files(folder_id: Optional[str] = None):
    """List PDF files from Google Drive"""
    try:
        files = await drive_service.list_pdf_files(folder_id)
        return [DriveFileInfo(**file) for file in files]
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list Drive files: {str(e)}")


@app.post("/api/drive/sync", response_model=DriveSyncResponse, tags=["Google Drive"])
async def sync_drive_files(
    request: DriveSyncRequest,
    db: AsyncSession = Depends(get_db)
):
    """Sync PDF files from Google Drive"""
    try:
        # Get files to sync
        if request.file_ids:
            # Sync specific files
            files_to_sync = []
            for file_id in request.file_ids:
                file_info = drive_service.service.files().get(
                    fileId=file_id,
                    fields="id, name, mimeType, size"
                ).execute()
                files_to_sync.append(file_info)
        else:
            # Sync all files from folder
            files_to_sync = await drive_service.list_pdf_files(request.folder_id)

        # Ingest files
        synced_documents = []
        errors = []
        for file_info in files_to_sync:
            try:
                document = await ingest_drive_file(db, file_info)
                synced_documents.append(document)
            except Exception as e:
                errors.append(f"{file_info['name']}: {str(e)}")

        return DriveSyncResponse(
            synced_count=len(synced_documents),
            failed_count=len(errors),
            files=synced_documents,
            errors=errors if errors else None
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# Chat Endpoints
@app.post("/api/chat", tags=["Chat"])
async def chat(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db)
):
    """
    Chat with documents. Returns streaming response by default.
    """
    try:
        if request.stream:
            # Streaming response
            async def generate():
                full_response = ""
                sources = []

                async for chunk in rag_engine.chat(
                    db=db,
                    query=request.message,
                    document_ids=request.document_ids,
                    llm_provider=request.llm_provider,
                    conversation_history=request.conversation_history,
                    stream=True
                ):
                    if chunk["type"] == "content":
                        full_response += chunk["content"]
                        # Send SSE format
                        yield f"data: {json.dumps({'type': 'content', 'content': chunk['content']})}\n\n"
                    elif chunk["type"] == "sources":
                        sources = chunk["sources"]
                        yield f"data: {json.dumps({'type': 'sources', 'sources': sources})}\n\n"

                # Send done signal
                yield f"data: {json.dumps({'type': 'done'})}\n\n"

            return StreamingResponse(
                generate(),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no"
                }
            )
        else:
            # Non-streaming response
            full_response = ""
            sources = []

            async for chunk in rag_engine.chat(
                db=db,
                query=request.message,
                document_ids=request.document_ids,
                llm_provider=request.llm_provider,
                conversation_history=request.conversation_history,
                stream=False
            ):
                if chunk["type"] == "content":
                    full_response += chunk["content"]
                elif chunk["type"] == "sources":
                    sources = chunk["sources"]

            return ChatResponse(
                response=full_response,
                sources=sources
            )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# LLM Configuration Endpoints
@app.get("/api/config/llm", response_model=LLMConfigResponse, tags=["Configuration"])
async def get_llm_config():
    """Get current LLM configuration"""
    return LLMConfigResponse(
        current_provider=settings.default_llm_provider,
        gemini_configured=bool(settings.gemini_api_key),
        ollama_configured=bool(settings.ollama_base_url)
    )


@app.post("/api/config/llm", tags=["Configuration"])
async def update_llm_config(config: LLMConfig):
    """
    Update LLM configuration (runtime).
    Note: This updates runtime config, not env file.
    """
    if config.provider == "gemini":
        if config.api_key:
            settings.gemini_api_key = config.api_key
            # Reset model to pick up new key
            rag_engine.gemini_model = None
    elif config.provider == "ollama":
        if config.ollama_url:
            settings.ollama_base_url = config.ollama_url
        if config.model:
            settings.ollama_model = config.model
        # Reset model
        rag_engine.ollama_model = None

    settings.default_llm_provider = config.provider

    return {"message": "LLM configuration updated successfully"}


# Root endpoint
@app.get("/", tags=["System"])
async def root():
    """API root endpoint"""
    return {
        "name": "OpenNoteRAG API",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
