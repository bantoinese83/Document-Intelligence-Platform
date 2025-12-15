"""NLP (Natural Language Processing) service for text chunking and embeddings.

This module handles text chunking, embedding generation using SentenceTransformers,
and indexing of document text chunks with their vector embeddings.
"""

from __future__ import annotations

from collections.abc import Iterable

from halo import Halo
from loguru import logger
from sentence_transformers import SentenceTransformer
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session

from app.config import get_settings
from app.exceptions import DatabaseError, EmbeddingError
from app.models import Document, DocumentPage, TextChunk

settings = get_settings()

# Global model instance; in production you may want lifecycle management
_embedding_model: SentenceTransformer | None = None


def get_embedding_model() -> SentenceTransformer:
    """Get or initialize the SentenceTransformer embedding model.

    The model is loaded lazily on first use and cached for subsequent calls.

    Returns:
        SentenceTransformer: The embedding model instance.

    Raises:
        EmbeddingError: If model fails to load.

    Example:
        ```python
        model = get_embedding_model()
        embedding = model.encode("Hello world")
        ```
    """
    global _embedding_model
    if _embedding_model is None:
        logger.info(f"Loading embedding model: {settings.EMBEDDING_MODEL_NAME}")
        try:
            with Halo(text="Loading embedding model", spinner="dots") as spinner:
                _embedding_model = SentenceTransformer(settings.EMBEDDING_MODEL_NAME)
                spinner.succeed("Embedding model loaded")
            logger.info("Embedding model ready")
        except Exception as e:
            logger.error(f"Failed to load embedding model: {e}")
            raise EmbeddingError(f"Failed to load embedding model: {e}") from e
    return _embedding_model


def simple_chunk_text(text: str, max_tokens: int = 256) -> list[str]:
    """Split text into chunks by word count.

    This is a simple chunking strategy. For production, consider using
    a tokenizer-aware splitter that respects sentence boundaries.

    Args:
        text: Text to chunk.
        max_tokens: Maximum number of words per chunk (default: 256).

    Returns:
        list[str]: List of text chunks. Returns empty list if input is empty.

    Example:
        ```python
        chunks = simple_chunk_text("Long text here...", max_tokens=100)
        # Returns: ["chunk 1...", "chunk 2...", ...]
        ```
    """
    if not text:
        return []
    words = text.split()
    # Use list comprehension with generator expression for efficiency
    return [
        chunk
        for i in range(0, len(words), max_tokens)
        if (chunk := " ".join(words[i : i + max_tokens])).strip()
    ]


def embed_chunks(chunks: Iterable[str]) -> list[list[float]]:
    """Generate vector embeddings for text chunks.

    Args:
        chunks: Iterable of text chunks to embed.

    Returns:
        list[list[float]]: List of embedding vectors (384 dimensions for MiniLM).
                          Returns empty list if no valid chunks provided.

    Raises:
        EmbeddingError: If embedding generation fails.

    Example:
        ```python
        chunks = ["First chunk", "Second chunk"]
        embeddings = embed_chunks(chunks)
        # Returns: [[0.1, 0.2, ...], [0.3, 0.4, ...]]
        ```
    """
    chunks_list = list(chunks)
    if not chunks_list:
        logger.warning("No chunks provided for embedding")
        return []

    # Filter out empty chunks
    non_empty_chunks = [chunk for chunk in chunks_list if chunk and chunk.strip()]
    if not non_empty_chunks:
        logger.warning("All chunks are empty")
        return []

    logger.debug(f"Generating embeddings for {len(non_empty_chunks)} chunks")
    try:
        model = get_embedding_model()
        with Halo(
            text=f"Embedding {len(non_empty_chunks)} chunks", spinner="dots"
        ) as spinner:
            vectors = model.encode(non_empty_chunks, convert_to_numpy=False)
            # ensure plain Python lists for ORM
            result = [v.tolist() for v in vectors]
            if len(result) != len(non_empty_chunks):
                raise EmbeddingError(
                    f"Embedding count mismatch: expected {len(non_empty_chunks)}, got {len(result)}"
                )
            spinner.succeed(f"Generated {len(result)} embeddings")
        return result
    except Exception as e:
        logger.error(f"Error generating embeddings: {e}")
        raise EmbeddingError(f"Failed to generate embeddings: {e}") from e


def index_document_text(
    db: Session, document: Document, pages: list[DocumentPage]
) -> list[TextChunk]:
    """Index document text by chunking pages and generating embeddings.

    Processes each page, chunks the text, generates embeddings, and creates
    TextChunk records in the database.

    Args:
        db: Database session.
        document: Document to index.
        pages: List of DocumentPage objects with extracted text.

    Returns:
        list[TextChunk]: List of created TextChunk records.

    Raises:
        DatabaseError: If database operation fails.

    Example:
        ```python
        chunks = index_document_text(db, document, pages)
        print(f"Created {len(chunks)} text chunks")
        ```
    """
    if not pages:
        logger.warning(f"No pages to index for document {document.id}")
        document.status = "indexed"
        db.commit()
        return []

    logger.info(f"Indexing document {document.id} with {len(pages)} pages")
    chunks_created: list[TextChunk] = []

    # Cache document attributes for performance
    doc_id = document.id
    doc_filename = document.filename

    try:
        with Halo(text="Indexing document", spinner="dots") as spinner:
            for page_idx, page in enumerate(pages, 1):
                try:
                    chunks = simple_chunk_text(page.text or "")
                    if not chunks:
                        logger.debug(f"Page {page.page_number} has no text chunks")
                        continue

                    logger.debug(
                        f"Processing page {page.page_number}: {len(chunks)} chunks"
                    )
                    embeddings = embed_chunks(chunks)

                    if len(embeddings) != len(chunks):
                        logger.error(
                            f"Embedding count mismatch for page {page.page_number}: "
                            f"expected {len(chunks)}, got {len(embeddings)}"
                        )
                        continue

                    page_id = page.id
                    page_num = page.page_number

                    # Use list comprehension for chunk creation
                    page_chunks = [
                        TextChunk(
                            document_id=doc_id,
                            page_id=page_id,
                            chunk_index=idx,
                            text=chunk_text,
                            embedding=emb,
                    chunk_metadata={
                        "page_number": page_num,
                        "filename": doc_filename,
                    },
                        )
                        for idx, (chunk_text, emb) in enumerate(
                            zip(chunks, embeddings, strict=True)
                        )
                    ]

                    # Batch add chunks
                    db.add_all(page_chunks)
                    chunks_created.extend(page_chunks)
                    spinner.text = f"Indexed page {page_idx}/{len(pages)}"
                except EmbeddingError as e:
                    logger.error(f"Embedding error for page {page.page_number}: {e}")
                    # Continue with other pages
                    continue
                except Exception as e:
                    logger.error(f"Error processing page {page.page_number}: {e}")
                    # Continue with other pages
                    continue

            if chunks_created:
                document.status = "indexed"
                db.commit()

                # Batch refresh
                for chunk in chunks_created:
                    db.refresh(chunk)
                db.refresh(document)

                spinner.succeed(
                    f"Document indexed: {len(chunks_created)} chunks created"
                )
            else:
                logger.warning(f"No chunks created for document {document.id}")
                document.status = "indexed"  # Still mark as indexed even if no chunks
                db.commit()
                spinner.warn("Document indexed but no chunks created")

        logger.info(
            f"Document {document.id} indexed successfully: {len(chunks_created)} chunks"
        )
        return chunks_created
    except SQLAlchemyError as e:
        logger.error(f"Database error during indexing: {e}")
        db.rollback()
        document.status = "error"
        db.commit()
        raise DatabaseError(f"Failed to index document: {e}") from e
