"""
Pydantic schemas for API request/response validation
"""
from datetime import datetime
from typing import Optional, List, Literal
from pydantic import BaseModel, Field


# Document Schemas
class DocumentBase(BaseModel):
    """Base document schema"""
    filename: str
    source: Literal["upload", "google_drive"]


class DocumentCreate(DocumentBase):
    """Schema for creating a document"""
    drive_file_id: Optional[str] = None
    file_path: Optional[str] = None
    file_size: Optional[int] = None
    mime_type: str = "application/pdf"


class DocumentResponse(DocumentBase):
    """Schema for document response"""
    id: int
    drive_file_id: Optional[str] = None
    file_size: Optional[int] = None
    total_chunks: int = 0
    status: str
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# Chat Schemas
class ChatMessage(BaseModel):
    """Schema for a single chat message"""
    role: Literal["user", "assistant", "system"]
    content: str


class ChatRequest(BaseModel):
    """Schema for chat request"""
    message: str = Field(..., min_length=1, max_length=5000)
    document_ids: Optional[List[int]] = None  # If None, search all documents
    llm_provider: Optional[Literal["gemini", "ollama"]] = None  # Override default
    stream: bool = True
    conversation_history: Optional[List[ChatMessage]] = None


class ChatResponse(BaseModel):
    """Schema for chat response (non-streaming)"""
    response: str
    sources: List[dict]  # List of source chunks with metadata


# Configuration Schemas
class LLMConfig(BaseModel):
    """Schema for LLM configuration"""
    provider: Literal["gemini", "ollama"]
    api_key: Optional[str] = None  # For Gemini
    ollama_url: Optional[str] = None  # For Ollama
    model: Optional[str] = None  # Model name for Ollama


class LLMConfigResponse(BaseModel):
    """Schema for current LLM configuration"""
    current_provider: str
    gemini_configured: bool
    ollama_configured: bool


# Google Drive Schemas
class DriveFileInfo(BaseModel):
    """Schema for Google Drive file information"""
    id: str
    name: str
    mimeType: str
    size: Optional[int] = None
    createdTime: Optional[str] = None
    modifiedTime: Optional[str] = None


class DriveSyncRequest(BaseModel):
    """Schema for syncing files from Google Drive"""
    folder_id: Optional[str] = None  # If None, sync from root
    file_ids: Optional[List[str]] = None  # Specific files to sync


class DriveSyncResponse(BaseModel):
    """Schema for drive sync response"""
    synced_count: int
    failed_count: int
    files: List[DocumentResponse]
    errors: Optional[List[str]] = None


# System Schemas
class HealthCheck(BaseModel):
    """Schema for health check response"""
    status: str
    database: str
    embedding_model: str
    llm_provider: str


class ErrorResponse(BaseModel):
    """Schema for error responses"""
    detail: str
    error_type: Optional[str] = None
