"""FastAPI application entry point and API routes.

This module defines the FastAPI application, API endpoints, exception handlers,
and application lifecycle management.
"""

from contextlib import asynccontextmanager

import uvicorn
from fastapi import Depends, FastAPI, File, HTTPException, Path, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, SQLModel

from app.config import get_settings
from app.database import engine, get_db
from app.exceptions import (
    DatabaseError,
    EmbeddingError,
    FileProcessingError,
    OCRProcessingError,
    StorageError,
    ValidationError,
)
from app.logger import setup_logger
from app.models import Document, DocumentPage, TextChunk  # Import all models to register with SQLModel
from app.pipeline import run_full_ingestion_pipeline
from app.schemas import DocumentDetail, SearchResponse
from app.services.search import semantic_search

settings = get_settings()

# Initialize logger
setup_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan events (startup and shutdown).

    Args:
        app: FastAPI application instance.

    Yields:
        None: Control returns to FastAPI after startup, before shutdown.
    """
    # Startup
    logger.info("Starting Document Intelligence Platform")
    try:
        # In production, use migrations; for demo just create tables
        SQLModel.metadata.create_all(engine)
        logger.info("Database tables initialized")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        raise
    yield
    # Shutdown (if needed, add cleanup code here)
    logger.info("Shutting down Document Intelligence Platform")


app = FastAPI(title=settings.PROJECT_NAME, lifespan=lifespan)

# CORS (tune for your environment)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # restrict in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ValidationError)
async def validation_error_handler(_request, exc: ValidationError):
    """Handle validation errors."""
    logger.warning(f"Validation error: {exc}")
    return JSONResponse(
        status_code=400,
        content={"detail": str(exc), "error_type": "validation_error"},
    )


@app.exception_handler(StorageError)
async def storage_error_handler(_request, exc: StorageError):
    """Handle storage errors."""
    logger.error(f"Storage error: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": f"Storage error: {exc!s}", "error_type": "storage_error"},
    )


@app.exception_handler(FileProcessingError)
async def file_processing_error_handler(_request, exc: FileProcessingError):
    """Handle file processing errors."""
    logger.error(f"File processing error: {exc}")
    return JSONResponse(
        status_code=500,
        content={
            "detail": f"File processing error: {exc!s}",
            "error_type": "file_processing_error",
        },
    )


@app.exception_handler(OCRProcessingError)
async def ocr_error_handler(_request, exc: OCRProcessingError):
    """Handle OCR errors."""
    logger.error(f"OCR error: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": f"OCR processing error: {exc!s}", "error_type": "ocr_error"},
    )


@app.exception_handler(EmbeddingError)
async def embedding_error_handler(_request, exc: EmbeddingError):
    """Handle embedding errors."""
    logger.error(f"Embedding error: {exc}")
    return JSONResponse(
        status_code=500,
        content={
            "detail": f"Embedding generation error: {exc!s}",
            "error_type": "embedding_error",
        },
    )


@app.exception_handler(DatabaseError)
async def database_error_handler(_request, exc: DatabaseError):
    """Handle database errors."""
    logger.error(f"Database error: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": f"Database error: {exc!s}", "error_type": "database_error"},
    )


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_error_handler(_request, exc: SQLAlchemyError):
    """Handle SQLAlchemy errors."""
    logger.error(f"SQLAlchemy error: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Database operation failed", "error_type": "database_error"},
    )


def _get_pages_count(db: Session, document_id: int) -> int:
    """Helper function to get page count for a document.

    Args:
        db: Database session.
        document_id: Document ID to query.

    Returns:
        int: Number of pages for the document.
    """
    return (
        db.query(DocumentPage).filter(DocumentPage.document_id == document_id).count()
    )


@app.post(
    f"{settings.API_V1_PREFIX}/documents",
    response_model=DocumentDetail,
    summary="Upload and process a document",
    description="Upload a PDF or image file to be processed through OCR and indexing.",
    response_description="Document details including processing status and page count.",
)
async def upload_document(
    file: UploadFile = File(..., description="PDF or image file to upload"),
    db: Session = Depends(get_db),
) -> DocumentDetail:
    """Upload and process a document through the full ingestion pipeline.

    This endpoint accepts a file upload and processes it through:
    - File storage
    - OCR text extraction
    - Text chunking and embedding generation
    - Database indexing

    Args:
        file: Uploaded file (PDF or image).
        db: Database session (injected).

    Returns:
        DocumentDetail: Document information with processing status.

    Raises:
        HTTPException: 400 if file is invalid, 500 if processing fails.

    Example:
        ```bash
        curl -X POST "http://localhost:8000/api/v1/documents" \
          -F "file=@document.pdf"
        ```
    """
    if not file.filename:
        logger.warning("Upload attempt without filename")
        raise HTTPException(status_code=400, detail="File must have a name")

    # Validate file extension
    filename_lower = file.filename.lower()
    allowed_extensions = {".pdf", ".png", ".jpg", ".jpeg", ".tiff", ".bmp", ".gif"}
    file_ext = (
        filename_lower[filename_lower.rfind(".") :] if "." in filename_lower else ""
    )
    if file_ext and file_ext not in allowed_extensions:
        logger.warning(f"Unsupported file extension: {file_ext}")
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type. Allowed: {', '.join(allowed_extensions)}",
        )

    logger.info(f"Processing document upload: {file.filename} ({file.content_type})")
    try:
        doc = run_full_ingestion_pipeline(db, file, mime_type=file.content_type)
        logger.info(f"Document {doc.id} processed successfully")

        pages_count = _get_pages_count(db, doc.id)
        return DocumentDetail(
            id=doc.id,
            filename=doc.filename,
            mime_type=doc.mime_type,
            status=doc.status,
            pages_count=pages_count,
        )
    except FileProcessingError as e:
        # Error handlers will catch this, but log it here too
        logger.error(f"File processing failed: {e}")
        raise


@app.get(
    f"{settings.API_V1_PREFIX}/documents/{{document_id}}",
    response_model=DocumentDetail,
    summary="Get document by ID",
    description="Retrieve document information including status and page count.",
    response_description="Document details.",
)
def get_document(
    document_id: int = Path(..., description="Document ID", gt=0),
    db: Session = Depends(get_db),
) -> DocumentDetail:
    """Retrieve document details by ID.

    Args:
        document_id: Unique document identifier (must be > 0).
        db: Database session (injected).

    Returns:
        DocumentDetail: Document information.

    Raises:
        HTTPException: 400 if ID is invalid, 404 if not found, 500 on error.

    Example:
        ```bash
        curl "http://localhost:8000/api/v1/documents/1"
        ```
    """
    if document_id < 1:
        raise HTTPException(status_code=400, detail="Invalid document ID")

    logger.debug(f"Fetching document {document_id}")
    try:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            logger.warning(f"Document {document_id} not found")
            raise HTTPException(status_code=404, detail="Document not found")

        pages_count = _get_pages_count(db, doc.id)
        return DocumentDetail(
            id=doc.id,
            filename=doc.filename,
            mime_type=doc.mime_type,
            status=doc.status,
            pages_count=pages_count,
        )
    except SQLAlchemyError as e:
        logger.error(f"Database error fetching document: {e}")
        raise HTTPException(status_code=500, detail="Database error") from e


@app.get(
    f"{settings.API_V1_PREFIX}/search",
    response_model=SearchResponse,
    summary="Semantic search",
    description="Perform semantic search over indexed document chunks using vector similarity.",
    response_description="Search results with similarity scores.",
)
def search(
    q: str = Query(..., min_length=1, max_length=1000, description="Search query"),
    k: int = Query(10, ge=1, le=50, description="Number of results to return"),
    db: Session = Depends(get_db),
) -> SearchResponse:
    """Perform semantic search over documents.

    Uses vector embeddings to find the most semantically similar text chunks
    to the query. Results are sorted by similarity score (lower = more similar).

    Args:
        q: Search query text (1-1000 characters).
        k: Number of results to return (1-50, default: 10).
        db: Database session (injected).

    Returns:
        SearchResponse: Query and list of matching chunks with scores.

    Raises:
        HTTPException: 400 if query is invalid, 500 on error.

    Example:
        ```bash
        curl "http://localhost:8000/api/v1/search?q=artificial+intelligence&k=5"
        ```
    """
    # Additional validation
    query = q.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Search query cannot be empty")

    if len(query) > 1000:  # Reasonable limit
        raise HTTPException(
            status_code=400, detail="Search query is too long (max 1000 characters)"
        )

    logger.info(f"Search query: '{query}' (k={k})")
    try:
        results = semantic_search(db, query=query, k=k)
        logger.info(f"Search returned {len(results)} results")
        return SearchResponse(query=query, results=results)
    except (ValidationError, EmbeddingError, DatabaseError) as e:
        # Error handlers will catch these, but log here
        logger.error(f"Search error: {e}")
        raise


if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
