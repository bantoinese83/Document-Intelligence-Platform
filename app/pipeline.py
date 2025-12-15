"""Document ingestion pipeline orchestration.

This module orchestrates the complete document processing pipeline:
file upload, OCR extraction, text chunking, and embedding generation.
"""

from pathlib import Path

from loguru import logger
from sqlmodel import Session

from app.exceptions import (
    DatabaseError,
    EmbeddingError,
    FileProcessingError,
    OCRProcessingError,
    StorageError,
    ValidationError,
)
from app.models import Document
from app.services import ingestion, nlp, ocr


def run_full_ingestion_pipeline(
    db: Session, file, mime_type: str | None = None
) -> Document:
    """Run the complete document ingestion pipeline.

    This function orchestrates the entire document processing workflow:
    1. Save uploaded file to storage
    2. Create Document record in database
    3. Extract text from pages using OCR
    4. Chunk text and generate embeddings
    5. Index chunks in database

    Args:
        db: Database session.
        file: FastAPI UploadFile object.
        mime_type: Optional MIME type (auto-detected if not provided).

    Returns:
        Document: The created and processed document record.

    Raises:
        FileProcessingError: If any step of the pipeline fails.
        StorageError: If file storage fails.
        OCRProcessingError: If OCR extraction fails.
        EmbeddingError: If embedding generation fails.
        DatabaseError: If database operations fail.

    Example:
        ```python
        doc = run_full_ingestion_pipeline(db, upload_file)
        print(f"Document {doc.id} processed successfully")
        ```
    """
    logger.info(f"Starting ingestion pipeline for: {file.filename}")
    doc = None
    path = None

    try:
        # Use or operator for cleaner default value
        mime = mime_type or file.content_type or "application/octet-stream"

        logger.debug("Step 1/4: Saving file to storage")
        try:
            path = ingestion.save_upload_to_disk(file)
        except (StorageError, ValidationError) as e:
            logger.error(f"File storage failed: {e}")
            raise FileProcessingError(f"Failed to save file: {e}") from e

        logger.debug("Step 2/4: Creating document record")
        try:
            doc = ingestion.create_document_record(
                db=db,
                filename=file.filename,
                mime_type=mime,
                path=path,
            )
        except (DatabaseError, ValidationError) as e:
            logger.error(f"Document record creation failed: {e}")
            # Clean up saved file if document creation fails
            if path:
                try:
                    Path(path).unlink()
                    logger.info(f"Cleaned up file: {path}")
                except Exception as cleanup_error:
                    logger.warning(f"Failed to cleanup file {path}: {cleanup_error}")
            raise FileProcessingError(f"Failed to create document record: {e}") from e

        logger.debug("Step 3/4: Extracting text pages (OCR)")
        try:
            pages = ocr.extract_text_pages(db, doc)
            if not pages:
                logger.warning(f"No pages extracted for document {doc.id}")
        except (OCRProcessingError, ValidationError, DatabaseError) as e:
            logger.error(f"OCR extraction failed: {e}")
            # Update document status
            if doc:
                doc.status = "ocr_failed"
                db.commit()
            raise FileProcessingError(f"OCR extraction failed: {e}") from e

        logger.debug("Step 4/4: Indexing document text")
        try:
            nlp.index_document_text(db, doc, pages)
        except (EmbeddingError, DatabaseError) as e:
            logger.error(f"Indexing failed: {e}")
            # Update document status
            if doc:
                doc.status = "indexing_failed"
                db.commit()
            raise FileProcessingError(f"Indexing failed: {e}") from e

        logger.info(f"Ingestion pipeline completed for document {doc.id}")
        return doc

    except FileProcessingError:
        # Re-raise file processing errors
        raise
    except Exception as e:
        logger.error(f"Unexpected error in ingestion pipeline: {e}")
        # Update document status if it was created
        if doc:
            try:
                doc.status = "error"
                db.commit()
            except Exception:
                pass
        raise FileProcessingError(f"Unexpected error in pipeline: {e}") from e
