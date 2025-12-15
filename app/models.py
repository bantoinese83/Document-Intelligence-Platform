"""Database models for the Document Intelligence Platform.

This module defines SQLModel-based database models for documents, pages, and text chunks.
All models use SQLModel which combines Pydantic validation with SQLAlchemy ORM capabilities.
"""

from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, Column, DateTime, Text, func
from sqlmodel import Field, Relationship, SQLModel


class Document(SQLModel, table=True):
    """Represents a document in the system.

    A document can be a PDF, image, or other supported file type that has been
    uploaded and processed through the ingestion pipeline.

    Attributes:
        id: Primary key, auto-generated.
        filename: Original filename of the uploaded document.
        original_path: File system path where the document is stored.
        mime_type: MIME type of the document (e.g., 'application/pdf').
        status: Processing status: 'ingested', 'ocr_done', 'indexed', 'error', etc.
        created_at: Timestamp when the document was created (UTC).
        updated_at: Timestamp when the document was last updated (UTC).
        pages: Relationship to DocumentPage objects containing extracted text.

    Example:
        ```python
        doc = Document(
            filename="report.pdf",
            original_path="/storage/abc123.pdf",
            mime_type="application/pdf",
            status="ingested"
        )
        ```
    """
    __tablename__ = "documents"

    id: int | None = Field(default=None, primary_key=True, index=True)
    filename: str = Field(max_length=255)
    original_path: str = Field(max_length=1024)
    mime_type: str = Field(max_length=128)
    status: str = Field(default="ingested", max_length=32)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column=Column(DateTime(timezone=True), server_default=func.now()),
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column=Column(
            DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
        ),
    )

    pages: list["DocumentPage"] = Relationship(
        back_populates="document",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )


class DocumentPage(SQLModel, table=True):
    """Represents a single page extracted from a document.

    Each page contains the OCR-extracted text and metadata about the page.

    Attributes:
        id: Primary key, auto-generated.
        document_id: Foreign key to the parent Document.
        page_number: Page number within the document (1-indexed).
        text: OCR-extracted text content from the page.
        page_metadata: Additional metadata (source path, MIME type, etc.).
        document: Relationship to the parent Document.
        chunks: Relationship to TextChunk objects created from this page.

    Example:
        ```python
        page = DocumentPage(
            document_id=1,
            page_number=1,
            text="Extracted text content...",
            page_metadata={"source_path": "/path/to/file.pdf"}
        )
        ```
    """
    __tablename__ = "document_pages"

    id: int | None = Field(default=None, primary_key=True)
    document_id: int = Field(foreign_key="documents.id", index=True)
    page_number: int
    text: str | None = Field(default=None, sa_column=Column(Text))
    page_metadata: dict | None = Field(
        default=None, sa_column=Column("metadata", JSON)
    )

    document: Document = Relationship(back_populates="pages")
    chunks: list["TextChunk"] = Relationship(
        back_populates="page",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )


class TextChunk(SQLModel, table=True):
    """Represents a text chunk with its embedding vector.

    Text chunks are created by splitting document pages into smaller pieces,
    which are then embedded for semantic search.

    Attributes:
        id: Primary key, auto-generated.
        document_id: Foreign key to the parent Document.
        page_id: Foreign key to the parent DocumentPage.
        chunk_index: Index of this chunk within the page (0-indexed).
        text: The text content of this chunk.
        embedding: Vector embedding of the text (384 dimensions for MiniLM model).
        chunk_metadata: Additional metadata (page number, filename, etc.).
        page: Relationship to the parent DocumentPage.

    Example:
        ```python
        chunk = TextChunk(
            document_id=1,
            page_id=1,
            chunk_index=0,
            text="This is a text chunk...",
            embedding=[0.1, 0.2, ...],  # 384-dimensional vector
            chunk_metadata={"page_number": 1, "filename": "doc.pdf"}
        )
        ```
    """
    __tablename__ = "text_chunks"

    id: int | None = Field(default=None, primary_key=True)
    document_id: int = Field(foreign_key="documents.id")
    page_id: int = Field(foreign_key="document_pages.id", index=True)
    chunk_index: int
    text: str = Field(sa_column=Column(Text))
    embedding: list[float] = Field(sa_column=Column(Vector(384)))  # 384 dims for MiniLM
    chunk_metadata: dict | None = Field(
        default=None, sa_column=Column("metadata", JSON)
    )

    page: DocumentPage = Relationship(back_populates="chunks")
