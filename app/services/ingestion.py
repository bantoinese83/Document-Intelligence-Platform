"""File ingestion and storage service.

This module handles file uploads, storage, and document record creation
in the database. It provides functions for saving files to disk and
creating initial document records.
"""

import os
import uuid
from pathlib import Path

from fastapi import UploadFile
from loguru import logger
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session

from app.config import get_settings
from app.exceptions import DatabaseError, StorageError, ValidationError
from app.models import Document

settings = get_settings()

# Maximum file size: 100MB
MAX_FILE_SIZE = 100 * 1024 * 1024


def ensure_storage_dir() -> Path:
    """Ensure storage directory exists and is writable.

    Returns:
        Path: Path object pointing to the storage directory.

    Raises:
        StorageError: If directory cannot be created or is not writable.

    Example:
        ```python
        storage_path = ensure_storage_dir()
        # storage_path is now guaranteed to exist and be writable
        ```
    """
    try:
        base = Path(settings.STORAGE_PATH)
        base.mkdir(parents=True, exist_ok=True)
        # Check if directory is writable
        if not os.access(base, os.W_OK):
            raise StorageError(f"Storage directory is not writable: {base}")
        return base
    except PermissionError as e:
        logger.error(f"Permission denied creating storage directory: {e}")
        raise StorageError(f"Permission denied: {e}") from e
    except OSError as e:
        logger.error(f"OS error creating storage directory: {e}")
        raise StorageError(f"Failed to create storage directory: {e}") from e


def save_upload_to_disk(file: UploadFile, chunk_size: int = 1024 * 1024) -> str:
    """Save uploaded file to disk with configurable chunk size.

    Args:
        file: FastAPI UploadFile object containing the file data.
        chunk_size: Size of chunks to read/write (default: 1MB).

    Returns:
        str: Absolute path to the saved file.

    Raises:
        ValidationError: If file is empty, missing filename, or exceeds size limit.
        StorageError: If file cannot be written to disk.

    Example:
        ```python
        path = save_upload_to_disk(upload_file)
        print(f"File saved to: {path}")
        ```
    """
    if not file.filename:
        raise ValidationError("File must have a filename")

    # Validate file size
    file.file.seek(0, os.SEEK_END)
    file_size = file.file.tell()
    file.file.seek(0)

    if file_size == 0:
        raise ValidationError("File is empty")
    if file_size > MAX_FILE_SIZE:
        raise ValidationError(
            f"File size ({file_size} bytes) exceeds maximum allowed size ({MAX_FILE_SIZE} bytes)"
        )

    try:
        storage_dir = ensure_storage_dir()
        ext = Path(file.filename).suffix or ""
        safe_name = f"{uuid.uuid4().hex}{ext}"
        dst_path = storage_dir / safe_name

        logger.debug(f"Saving file {file.filename} to {dst_path}")

        # Use context manager for file operations
        with dst_path.open("wb") as out:
            # Cache read method for performance
            read_chunk = file.file.read
            bytes_written = 0
            try:
                while chunk := read_chunk(chunk_size):
                    out.write(chunk)
                    bytes_written += len(chunk)
            except OSError as e:
                logger.error(f"Error writing file: {e}")
                # Clean up partial file
                if dst_path.exists():
                    dst_path.unlink()
                raise StorageError(f"Failed to write file: {e}") from e

        # Verify file was written correctly
        if not dst_path.exists() or dst_path.stat().st_size == 0:
            raise StorageError("File was not saved correctly")

        logger.info(f"File saved: {dst_path} ({bytes_written} bytes)")
        return str(dst_path)
    except PermissionError as e:
        logger.error(f"Permission denied saving file: {e}")
        raise StorageError(f"Permission denied: {e}") from e
    except OSError as e:
        logger.error(f"OS error saving file: {e}")
        raise StorageError(f"Failed to save file: {e}") from e


def create_document_record(
    db: Session, filename: str, mime_type: str, path: str
) -> Document:
    """Create and persist a new document record in the database.

    Args:
        db: Database session.
        filename: Original filename of the document.
        mime_type: MIME type of the document.
        path: File system path where the document is stored.

    Returns:
        Document: The created document record with ID assigned.

    Raises:
        ValidationError: If filename is empty or path doesn't exist.
        DatabaseError: If database operation fails.

    Example:
        ```python
        doc = create_document_record(
            db=db,
            filename="report.pdf",
            mime_type="application/pdf",
            path="/storage/abc123.pdf"
        )
        print(f"Created document with ID: {doc.id}")
        ```
    """
    if not filename:
        raise ValidationError("Filename cannot be empty")
    if not path or not Path(path).exists():
        raise ValidationError(f"File path does not exist: {path}")

    logger.debug(f"Creating document record: {filename}")
    try:
        doc = Document(
            filename=filename,
            mime_type=mime_type,
            original_path=path,
            status="ingested",
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        logger.info(f"Document record created: ID={doc.id}, filename={filename}")
        return doc
    except SQLAlchemyError as e:
        logger.error(f"Database error creating document record: {e}")
        db.rollback()
        raise DatabaseError(f"Failed to create document record: {e}") from e
    except Exception as e:
        logger.error(f"Unexpected error creating document record: {e}")
        db.rollback()
        raise DatabaseError(f"Unexpected error: {e}") from e
