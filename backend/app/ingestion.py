"""
Document ingestion pipeline: Load, chunk, embed, and store documents
"""
import os
import json
from typing import List, Optional, Tuple
from pathlib import Path
import asyncio
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pypdf import PdfReader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from sentence_transformers import SentenceTransformer
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
import io

from app.models import Document, Embedding
from app.config import settings


class EmbeddingService:
    """Service for generating embeddings using sentence-transformers"""

    def __init__(self):
        self.model = None
        self._executor = ThreadPoolExecutor(max_workers=4)

    def _load_model(self):
        """Lazy load the embedding model"""
        if self.model is None:
            self.model = SentenceTransformer(settings.embedding_model)

    def _encode_sync(self, texts: List[str]) -> List[List[float]]:
        """Synchronous encoding (runs in thread pool)"""
        self._load_model()
        embeddings = self.model.encode(texts, show_progress_bar=False)
        return embeddings.tolist()

    async def encode(self, texts: List[str]) -> List[List[float]]:
        """
        Async wrapper for encoding texts to embeddings.
        Runs the synchronous encode in a thread pool.
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(self._executor, self._encode_sync, texts)


# Global embedding service instance
embedding_service = EmbeddingService()


class GoogleDriveService:
    """Service for interacting with Google Drive API"""

    def __init__(self):
        self.service = None

    def _init_service(self):
        """Initialize Google Drive service"""
        if self.service is None and settings.google_service_account_json:
            try:
                # Parse service account JSON
                service_account_info = json.loads(settings.google_service_account_json)
                credentials = service_account.Credentials.from_service_account_info(
                    service_account_info,
                    scopes=['https://www.googleapis.com/auth/drive.readonly']
                )
                self.service = build('drive', 'v3', credentials=credentials)
            except Exception as e:
                raise ValueError(f"Failed to initialize Google Drive service: {str(e)}")

    async def list_pdf_files(self, folder_id: Optional[str] = None) -> List[dict]:
        """
        List all PDF files in Google Drive (or specific folder).
        Returns list of file metadata dicts.
        """
        self._init_service()
        if not self.service:
            raise ValueError("Google Drive service not configured")

        # Build query
        query = "mimeType='application/pdf' and trashed=false"
        if folder_id:
            query += f" and '{folder_id}' in parents"

        results = self.service.files().list(
            q=query,
            fields="files(id, name, mimeType, size, createdTime, modifiedTime)",
            pageSize=100
        ).execute()

        return results.get('files', [])

    async def download_file(self, file_id: str, destination_path: str) -> str:
        """
        Download a file from Google Drive.
        Returns the local file path.
        """
        self._init_service()
        if not self.service:
            raise ValueError("Google Drive service not configured")

        request = self.service.files().get_media(fileId=file_id)
        fh = io.BytesIO()

        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            status, done = downloader.next_chunk()

        # Write to file
        Path(destination_path).parent.mkdir(parents=True, exist_ok=True)
        with open(destination_path, 'wb') as f:
            f.write(fh.getvalue())

        return destination_path


# Global Drive service instance
drive_service = GoogleDriveService()


class DocumentProcessor:
    """Process documents: extract text, chunk, and embed"""

    def __init__(self):
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            length_function=len,
            separators=["\n\n", "\n", ". ", " ", ""]
        )

    async def extract_text_from_pdf(self, file_path: str) -> str:
        """
        Extract text from PDF file.
        Runs in thread pool to avoid blocking.
        """
        def _extract():
            reader = PdfReader(file_path)
            text = ""
            for page in reader.pages:
                text += page.extract_text() + "\n"
            return text

        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, _extract)

    async def chunk_text(self, text: str) -> List[str]:
        """Split text into chunks"""
        return self.text_splitter.split_text(text)

    async def process_document(
        self,
        db: AsyncSession,
        document: Document,
        file_path: str
    ) -> Tuple[bool, Optional[str]]:
        """
        Process a document: extract text, chunk, embed, and store.
        Returns (success, error_message).
        """
        try:
            # Update status
            document.status = "processing"
            await db.commit()

            # Extract text
            text = await self.extract_text_from_pdf(file_path)
            if not text.strip():
                raise ValueError("No text extracted from PDF")

            # Chunk text
            chunks = await self.chunk_text(text)
            if not chunks:
                raise ValueError("No chunks generated from text")

            # Generate embeddings
            embeddings = await embedding_service.encode(chunks)

            # Store embeddings in database
            for idx, (chunk, embedding) in enumerate(zip(chunks, embeddings)):
                db_embedding = Embedding(
                    document_id=document.id,
                    chunk_index=idx,
                    content=chunk,
                    embedding=embedding,
                    metadata=json.dumps({"page": idx // 3})  # Rough estimate
                )
                db.add(db_embedding)

            # Update document
            document.total_chunks = len(chunks)
            document.status = "completed"
            await db.commit()

            return True, None

        except Exception as e:
            # Update document with error
            document.status = "failed"
            document.error_message = str(e)
            await db.commit()
            return False, str(e)


# Global document processor instance
document_processor = DocumentProcessor()


async def ingest_local_file(
    db: AsyncSession,
    filename: str,
    file_path: str,
    file_size: int
) -> Document:
    """
    Ingest a locally uploaded file.
    Creates document record and processes it.
    """
    # Create document record
    document = Document(
        filename=filename,
        source="upload",
        file_path=file_path,
        file_size=file_size,
        mime_type="application/pdf",
        status="pending"
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)

    # Process document in background
    asyncio.create_task(document_processor.process_document(db, document, file_path))

    return document


async def ingest_drive_file(
    db: AsyncSession,
    drive_file_info: dict
) -> Document:
    """
    Ingest a file from Google Drive.
    Downloads, creates record, and processes it.
    """
    file_id = drive_file_info['id']
    filename = drive_file_info['name']

    # Check if already exists
    result = await db.execute(
        select(Document).where(Document.drive_file_id == file_id)
    )
    existing = result.scalar_one_or_none()
    if existing:
        return existing

    # Download file
    file_path = os.path.join(settings.upload_dir, f"drive_{file_id}.pdf")
    await drive_service.download_file(file_id, file_path)

    # Create document record
    document = Document(
        filename=filename,
        source="google_drive",
        drive_file_id=file_id,
        file_path=file_path,
        file_size=int(drive_file_info.get('size', 0)),
        mime_type="application/pdf",
        status="pending"
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)

    # Process document in background
    asyncio.create_task(document_processor.process_document(db, document, file_path))

    return document
