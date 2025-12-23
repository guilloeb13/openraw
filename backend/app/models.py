"""
SQLAlchemy models for documents and embeddings with pgvector support
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Index
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector
from app.database import Base
from app.config import settings


class Document(Base):
    """
    Document model to store metadata about uploaded/synced PDFs
    """
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(255), nullable=False)
    source = Column(String(50), nullable=False)  # 'upload' or 'google_drive'
    drive_file_id = Column(String(255), nullable=True, unique=True)  # For Google Drive files
    file_path = Column(String(512), nullable=True)  # Local file path
    file_size = Column(Integer, nullable=True)  # Size in bytes
    mime_type = Column(String(100), default="application/pdf")
    total_chunks = Column(Integer, default=0)
    status = Column(String(50), default="pending")  # pending, processing, completed, failed
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationship
    embeddings = relationship("Embedding", back_populates="document", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Document(id={self.id}, filename='{self.filename}', source='{self.source}')>"


class Embedding(Base):
    """
    Embedding model to store text chunks and their vector embeddings
    """
    __tablename__ = "embeddings"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    chunk_index = Column(Integer, nullable=False)  # Order of chunk in document
    content = Column(Text, nullable=False)  # The actual text chunk
    embedding = Column(Vector(settings.embedding_dimension), nullable=False)  # Vector embedding
    metadata = Column(Text, nullable=True)  # JSON string for additional metadata
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationship
    document = relationship("Document", back_populates="embeddings")

    # Create index for vector similarity search
    __table_args__ = (
        Index(
            "embeddings_vector_idx",
            "embedding",
            postgresql_using="ivfflat",
            postgresql_with={"lists": 100},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    def __repr__(self):
        return f"<Embedding(id={self.id}, document_id={self.document_id}, chunk_index={self.chunk_index})>"
