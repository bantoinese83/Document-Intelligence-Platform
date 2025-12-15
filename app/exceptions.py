"""Custom exception classes for the Document Intelligence Platform.

This module defines a hierarchy of custom exceptions for better error handling
and more specific error messages throughout the application.
"""


class DocumentIntelligenceError(Exception):
    """Base exception class for all document intelligence errors.

    All custom exceptions inherit from this class, allowing for
    broad exception catching when needed.

    Example:
        ```python
        try:
            process_document()
        except DocumentIntelligenceError as e:
            logger.error(f"Document processing error: {e}")
        ```
    """


class FileProcessingError(DocumentIntelligenceError):
    """Raised when file processing fails.

    This exception is raised during the overall file processing pipeline
    when any step fails (upload, OCR, indexing, etc.).

    Example:
        ```python
        raise FileProcessingError("Failed to process PDF: corrupted file")
        ```
    """


class OCRProcessingError(DocumentIntelligenceError):
    """Raised when OCR (Optical Character Recognition) processing fails.

    This exception is raised when Tesseract OCR fails to extract text
    from images or PDF pages.

    Example:
        ```python
        raise OCRProcessingError("Tesseract OCR failed: image too blurry")
        ```
    """


class EmbeddingError(DocumentIntelligenceError):
    """Raised when embedding generation fails.

    This exception is raised when the SentenceTransformer model fails
    to generate embeddings for text chunks.

    Example:
        ```python
        raise EmbeddingError("Failed to load embedding model: connection timeout")
        ```
    """


class DatabaseError(DocumentIntelligenceError):
    """Raised when database operations fail.

    This exception is raised when SQLAlchemy/SQLModel operations fail,
    such as connection errors, constraint violations, or transaction failures.

    Example:
        ```python
        raise DatabaseError("Failed to save document: connection lost")
        ```
    """


class ValidationError(DocumentIntelligenceError):
    """Raised when input validation fails.

    This exception is raised when user input or file data doesn't meet
    the required validation criteria.

    Example:
        ```python
        raise ValidationError("File size exceeds maximum allowed: 100MB")
        ```
    """


class StorageError(DocumentIntelligenceError):
    """Raised when file storage operations fail.

    This exception is raised when file system operations fail,
    such as permission errors, disk full, or path issues.

    Example:
        ```python
        raise StorageError("Failed to save file: permission denied")
        ```
    """
