"""Pydantic schemas for API request/response validation.

This module defines the data structures used for API serialization
and validation. These schemas ensure type safety and automatic
OpenAPI documentation generation.
"""

from pydantic import BaseModel, Field


class DocumentBase(BaseModel):
    """Base schema for document information.

    Attributes:
        id: Document ID.
        filename: Original filename.
        mime_type: MIME type of the document.
        status: Processing status.
    """

    id: int = Field(..., description="Unique document identifier")
    filename: str = Field(..., description="Original filename of the document")
    mime_type: str = Field(..., description="MIME type (e.g., 'application/pdf')")
    status: str = Field(..., description="Processing status")

    class Config:
        from_attributes = True  # Pydantic v2 (was orm_mode in v1)


class DocumentDetail(DocumentBase):
    """Detailed document information including page count.

    Attributes:
        pages_count: Number of pages extracted from the document.
    """

    pages_count: int = Field(..., description="Number of pages in the document")


class SearchResultChunk(BaseModel):
    """A single search result chunk with similarity score.

    Attributes:
        document_id: ID of the source document.
        page_number: Page number where the chunk was found.
        chunk_id: Unique identifier of the text chunk.
        score: Similarity score (lower is more similar for cosine distance).
        text: The text content of the chunk.
        metadata: Additional metadata about the chunk.
    """

    document_id: int = Field(..., description="Source document ID")
    page_number: int = Field(..., description="Page number where chunk was found")
    chunk_id: int = Field(..., description="Unique chunk identifier")
    score: float = Field(..., description="Similarity score (lower = more similar)")
    text: str = Field(..., description="Text content of the chunk")
    metadata: dict | None = Field(
        default=None, description="Additional chunk metadata"
    )


class SearchResponse(BaseModel):
    """Response schema for semantic search results.

    Attributes:
        query: The original search query.
        results: List of matching text chunks sorted by similarity.
    """

    query: str = Field(..., description="Original search query")
    results: list[SearchResultChunk] = Field(
        ..., description="List of matching chunks sorted by relevance"
    )
