"""Semantic search service using vector similarity.

This module provides semantic search functionality over document chunks
using pgvector's cosine distance for similarity matching.
"""

from __future__ import annotations

from loguru import logger
from pgvector.sqlalchemy import Vector
from sqlalchemy import cast, func
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, select

from app.exceptions import DatabaseError, EmbeddingError, ValidationError
from app.models import Document, DocumentPage, TextChunk
from app.schemas import SearchResultChunk
from app.services.nlp import get_embedding_model


def semantic_search(
    db: Session,
    query: str,
    k: int = 10,
) -> list[SearchResultChunk]:
    """Perform semantic search over document chunks using vector similarity.

    Generates an embedding for the query and finds the k most similar chunks
    using cosine distance in the vector space.

    Args:
        db: Database session.
        query: Search query text.
        k: Number of results to return (default: 10, max: 100).

    Returns:
        list[SearchResultChunk]: List of search results sorted by similarity
                                (lower score = more similar).

    Raises:
        ValidationError: If query is empty or k is invalid.
        EmbeddingError: If query embedding generation fails.
        DatabaseError: If database query fails.

    Example:
        ```python
        results = semantic_search(db, "artificial intelligence", k=5)
        for result in results:
            print(f"Score: {result.score}, Text: {result.text[:50]}")
        ```
    """
    if not query or not query.strip():
        raise ValidationError("Search query cannot be empty")

    if k < 1:
        raise ValidationError("k must be at least 1")
    if k > 100:  # Reasonable upper limit
        logger.warning(f"k={k} is very large, capping at 100")
        k = 100

    logger.debug(f"Performing semantic search: query='{query}', k={k}")
    try:
        model = get_embedding_model()
        query_vec = model.encode(query.strip()).tolist()
        if not query_vec or len(query_vec) == 0:
            raise EmbeddingError("Failed to generate query embedding")
        logger.debug(f"Query vector generated: {len(query_vec)} dimensions")
    except Exception as e:
        logger.error(f"Error generating query embedding: {e}")
        raise EmbeddingError(f"Failed to generate query embedding: {e}") from e

    try:
        # Cast query vector to pgvector Vector type for cosine_distance
        # pgvector's cosine_distance requires both arguments to be vector type
        query_vec_cast = cast(query_vec, Vector(384))

        # pgvector: use cosine_distance or inner product; adjust depending on your index
        stmt = (
            select(
                TextChunk,
                func.cosine_distance(TextChunk.embedding, query_vec_cast).label("score"),
                DocumentPage.page_number,
                Document.filename,
            )
            .join(DocumentPage, TextChunk.page_id == DocumentPage.id)
            .join(Document, TextChunk.document_id == Document.id)
            .order_by("score")
            .limit(k)
        )

        rows = db.execute(stmt).all()
        logger.debug(f"Search query returned {len(rows)} results")

        # Use list comprehension for cleaner code
        results = [
            SearchResultChunk(
                document_id=chunk.document_id,
                page_number=page_number,
                chunk_id=chunk.id,
                score=float(score),
                text=chunk.text or "",  # Ensure text is never None
                metadata={
                    "filename": filename,
                    **(chunk.chunk_metadata or {}),
                },
            )
            for chunk, score, page_number, filename in rows
        ]

        logger.info(f"Semantic search completed: {len(results)} results")
        return results
    except SQLAlchemyError as e:
        logger.error(f"Database error during search: {e}")
        raise DatabaseError(f"Search query failed: {e}") from e
    except Exception as e:
        logger.error(f"Unexpected error during search: {e}")
        raise DatabaseError(f"Unexpected search error: {e}") from e
