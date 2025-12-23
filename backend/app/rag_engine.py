"""
RAG Engine: Semantic search and LLM interaction
"""
from typing import List, Optional, AsyncGenerator, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
import google.generativeai as genai
from langchain_community.llms import Ollama
from langchain.callbacks.base import AsyncCallbackHandler

from app.models import Embedding, Document
from app.ingestion import embedding_service
from app.config import settings
from app.schemas import ChatMessage


class StreamingCallbackHandler(AsyncCallbackHandler):
    """Callback handler for streaming LLM responses"""

    def __init__(self):
        self.tokens = []

    async def on_llm_new_token(self, token: str, **kwargs) -> None:
        self.tokens.append(token)


class RAGEngine:
    """RAG engine for semantic search and response generation"""

    def __init__(self):
        self.gemini_model = None
        self.ollama_model = None

    def _init_gemini(self) -> None:
        """Initialize Gemini model"""
        if self.gemini_model is None and settings.gemini_api_key:
            genai.configure(api_key=settings.gemini_api_key)
            self.gemini_model = genai.GenerativeModel('gemini-1.5-flash')

    def _init_ollama(self) -> None:
        """Initialize Ollama model"""
        if self.ollama_model is None:
            self.ollama_model = Ollama(
                base_url=settings.ollama_base_url,
                model=settings.ollama_model
            )

    async def semantic_search(
        self,
        db: AsyncSession,
        query: str,
        document_ids: Optional[List[int]] = None,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Perform semantic search using pgvector.
        Returns list of relevant chunks with metadata.
        """
        # Generate query embedding
        query_embeddings = await embedding_service.encode([query])
        query_embedding = query_embeddings[0]

        # Build SQL query for vector similarity search
        if document_ids:
            # Search only in specified documents
            doc_filter = f"AND e.document_id IN ({','.join(map(str, document_ids))})"
        else:
            # Search all documents
            doc_filter = ""

        sql = text(f"""
            SELECT
                e.id,
                e.document_id,
                e.chunk_index,
                e.content,
                e.metadata,
                d.filename,
                d.source,
                1 - (e.embedding <=> :query_embedding) as similarity
            FROM embeddings e
            JOIN documents d ON e.document_id = d.id
            WHERE d.status = 'completed'
            {doc_filter}
            ORDER BY e.embedding <=> :query_embedding
            LIMIT :top_k
        """)

        result = await db.execute(
            sql,
            {
                "query_embedding": str(query_embedding),
                "top_k": top_k
            }
        )

        rows = result.fetchall()

        # Format results
        results = []
        for row in rows:
            results.append({
                "id": row[0],
                "document_id": row[1],
                "chunk_index": row[2],
                "content": row[3],
                "metadata": row[4],
                "filename": row[5],
                "source": row[6],
                "similarity": float(row[7])
            })

        return results

    def _build_prompt(
        self,
        query: str,
        context_chunks: List[Dict[str, Any]],
        conversation_history: Optional[List[ChatMessage]] = None
    ) -> str:
        """Build the prompt for the LLM"""
        # Build context from chunks
        context = "\n\n".join([
            f"[Source: {chunk['filename']}, Chunk {chunk['chunk_index']}]\n{chunk['content']}"
            for chunk in context_chunks
        ])

        # Build conversation history
        history = ""
        if conversation_history:
            for msg in conversation_history[-5:]:  # Last 5 messages
                history += f"{msg.role.upper()}: {msg.content}\n\n"

        # Build full prompt
        prompt = f"""You are a helpful AI assistant that answers questions based on the provided document context.

CONTEXT:
{context}

{history if history else ""}USER: {query}

ASSISTANT: Based on the provided context, I'll answer your question. If the answer isn't in the context, I'll say so."""

        return prompt

    async def generate_response_gemini(
        self,
        query: str,
        context_chunks: List[Dict[str, Any]],
        conversation_history: Optional[List[ChatMessage]] = None,
        stream: bool = True
    ) -> AsyncGenerator[str, None]:
        """
        Generate response using Gemini with streaming.
        Yields text chunks.
        """
        self._init_gemini()
        if not self.gemini_model:
            raise ValueError("Gemini not configured. Please set GEMINI_API_KEY")

        prompt = self._build_prompt(query, context_chunks, conversation_history)

        if stream:
            # Streaming response
            response = await self.gemini_model.generate_content_async(
                prompt,
                stream=True
            )
            async for chunk in response:
                if chunk.text:
                    yield chunk.text
        else:
            # Non-streaming response
            response = await self.gemini_model.generate_content_async(prompt)
            yield response.text

    async def generate_response_ollama(
        self,
        query: str,
        context_chunks: List[Dict[str, Any]],
        conversation_history: Optional[List[ChatMessage]] = None,
        stream: bool = True
    ) -> AsyncGenerator[str, None]:
        """
        Generate response using Ollama.
        Note: Ollama streaming through langchain is synchronous, so we wrap it.
        """
        self._init_ollama()
        if not self.ollama_model:
            raise ValueError("Ollama not configured")

        prompt = self._build_prompt(query, context_chunks, conversation_history)

        # Ollama doesn't have async streaming in langchain-community yet
        # So we do a simple invoke
        response = self.ollama_model.invoke(prompt)
        yield response

    async def chat(
        self,
        db: AsyncSession,
        query: str,
        document_ids: Optional[List[int]] = None,
        llm_provider: Optional[str] = None,
        conversation_history: Optional[List[ChatMessage]] = None,
        stream: bool = True
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Main chat function that orchestrates the RAG pipeline.
        Yields chunks with type 'content' or 'sources'.
        """
        # Determine LLM provider
        provider = llm_provider or settings.default_llm_provider

        # Perform semantic search
        context_chunks = await self.semantic_search(
            db,
            query,
            document_ids=document_ids,
            top_k=5
        )

        # If no context found
        if not context_chunks:
            yield {
                "type": "content",
                "content": "I couldn't find relevant information in the documents to answer your question."
            }
            yield {
                "type": "sources",
                "sources": []
            }
            return

        # Generate response based on provider
        if provider == "gemini":
            generator = self.generate_response_gemini(
                query, context_chunks, conversation_history, stream
            )
        else:
            generator = self.generate_response_ollama(
                query, context_chunks, conversation_history, stream
            )

        # Stream content
        async for chunk in generator:
            yield {
                "type": "content",
                "content": chunk
            }

        # Send sources at the end
        yield {
            "type": "sources",
            "sources": [
                {
                    "filename": chunk["filename"],
                    "chunk_index": chunk["chunk_index"],
                    "similarity": chunk["similarity"],
                    "preview": chunk["content"][:200] + "..." if len(chunk["content"]) > 200 else chunk["content"]
                }
                for chunk in context_chunks
            ]
        }


# Global RAG engine instance
rag_engine = RAGEngine()
