"""OCR (Optical Character Recognition) processing service.

This module handles text extraction from PDFs and images using Tesseract OCR.
It supports PDF conversion to images and OCR processing for various image formats.
"""

from __future__ import annotations

import mimetypes
from pathlib import Path

import pytesseract
from halo import Halo
from loguru import logger
from pdf2image import convert_from_path
from PIL import Image, UnidentifiedImageError
from pytesseract import TesseractError
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session

from app.config import get_settings
from app.exceptions import DatabaseError, OCRProcessingError, ValidationError
from app.models import Document, DocumentPage

settings = get_settings()

if settings.TESSERACT_CMD:
    pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD
    logger.info(f"Tesseract command set to: {settings.TESSERACT_CMD}")

# Verify Tesseract is available
try:
    pytesseract.get_tesseract_version()
except Exception as e:
    logger.warning(f"Tesseract may not be properly installed: {e}")


def detect_mime(file_path: str) -> str:
    """Detect MIME type of a file using file extension.

    Args:
        file_path: Path to the file.

    Returns:
        str: MIME type string (e.g., 'application/pdf', 'image/png').
             Returns 'application/octet-stream' if type cannot be determined.

    Example:
        ```python
        mime = detect_mime("/path/to/document.pdf")
        # Returns: "application/pdf"
        ```
    """
    mime, _ = mimetypes.guess_type(file_path)
    return mime or "application/octet-stream"


def ocr_image(image: Image.Image) -> str:
    """Extract text from a PIL Image using Tesseract OCR.

    Args:
        image: PIL Image object to process.

    Returns:
        str: Extracted text content (empty string if no text found).

    Raises:
        OCRProcessingError: If OCR processing fails.

    Example:
        ```python
        from PIL import Image
        img = Image.open("document.png")
        text = ocr_image(img)
        ```
    """
    if image is None:
        raise OCRProcessingError("Image is None")
    try:
        # Adjust configs for your language/domain as needed
        text = pytesseract.image_to_string(image)
        return text or ""
    except TesseractError as e:
        logger.error(f"Tesseract OCR error: {e}")
        raise OCRProcessingError(f"OCR processing failed: {e}") from e
    except Exception as e:
        logger.error(f"Unexpected OCR error: {e}")
        raise OCRProcessingError(f"Unexpected error during OCR: {e}") from e


def process_pdf_to_pages(file_path: str) -> list[tuple[int, str]]:
    """Process a PDF file and extract text from each page using OCR.

    Converts PDF pages to images and performs OCR on each page.

    Args:
        file_path: Path to the PDF file.

    Returns:
        list[tuple[int, str]]: List of (page_number, extracted_text) tuples.
                               Page numbers are 1-indexed.

    Raises:
        ValidationError: If PDF file doesn't exist.
        OCRProcessingError: If PDF conversion or OCR fails.

    Example:
        ```python
        pages = process_pdf_to_pages("/path/to/document.pdf")
        for page_num, text in pages:
            print(f"Page {page_num}: {text[:50]}...")
        ```
    """
    if not Path(file_path).exists():
        raise ValidationError(f"PDF file does not exist: {file_path}")

    logger.info(f"Processing PDF: {file_path}")
    try:
        with Halo(text="Converting PDF to images", spinner="dots") as spinner:
            pages = convert_from_path(file_path)
            if not pages:
                spinner.fail("PDF conversion produced no pages")
                raise OCRProcessingError("PDF conversion produced no pages")
            spinner.succeed(f"Converted {len(pages)} pages to images")
    except Exception as e:
        logger.error(f"PDF conversion error: {e}")
        raise OCRProcessingError(f"Failed to convert PDF to images: {e}") from e

    logger.info(f"Performing OCR on {len(pages)} pages")
    results = []
    for idx, img in enumerate(pages, start=1):
        try:
            with Halo(text=f"OCR page {idx}/{len(pages)}", spinner="dots") as spinner:
                text = ocr_image(img)
                results.append((idx, text))
                spinner.succeed(f"Page {idx} processed")
        except OCRProcessingError as e:
            logger.warning(f"OCR failed for page {idx}: {e}")
            # Continue with empty text for this page
            results.append((idx, ""))
            spinner.fail(f"Page {idx} OCR failed, using empty text")

    if not results:
        raise OCRProcessingError("No pages were processed successfully")

    logger.info(f"OCR completed: {len(results)} pages processed")
    return results


def process_image_file(file_path: str) -> list[tuple[int, str]]:
    """Process a single image file and extract text using OCR.

    Args:
        file_path: Path to the image file.

    Returns:
        list[tuple[int, str]]: List with single tuple (1, extracted_text).

    Raises:
        ValidationError: If image file doesn't exist.
        OCRProcessingError: If image format is unsupported or OCR fails.

    Example:
        ```python
        result = process_image_file("/path/to/image.png")
        page_num, text = result[0]
        ```
    """
    if not Path(file_path).exists():
        raise ValidationError(f"Image file does not exist: {file_path}")

    logger.info(f"Processing image: {file_path}")
    try:
        img = Image.open(file_path)
    except UnidentifiedImageError as e:
        logger.error(f"Cannot identify image format: {e}")
        raise OCRProcessingError(f"Unsupported image format: {e}") from e
    except Exception as e:
        logger.error(f"Error opening image: {e}")
        raise OCRProcessingError(f"Failed to open image: {e}") from e

    try:
        with Halo(text="Performing OCR", spinner="dots") as spinner:
            text = ocr_image(img)
            spinner.succeed("OCR completed")
        return [(1, text)]
    except OCRProcessingError as e:
        logger.warning(f"OCR failed for image: {e}")
        # Return empty text instead of failing completely
        return [(1, "")]
    finally:
        img.close()


def extract_text_pages(db: Session, document: Document) -> list[DocumentPage]:
    """Extract text from document pages using OCR and save to database.

    Determines file type and processes accordingly (PDF or image).
    Creates DocumentPage records for each extracted page.

    Args:
        db: Database session.
        document: Document record to process.

    Returns:
        list[DocumentPage]: List of created DocumentPage records.

    Raises:
        ValidationError: If document file doesn't exist.
        OCRProcessingError: If OCR processing fails.
        DatabaseError: If database operation fails.

    Example:
        ```python
        pages = extract_text_pages(db, document)
        print(f"Extracted {len(pages)} pages from document")
        ```
    """
    path = document.original_path
    if not Path(path).exists():
        logger.error(f"Document file not found: {path}")
        document.status = "error"
        db.commit()
        raise ValidationError(f"Document file does not exist: {path}")

    mime_type = detect_mime(path)
    logger.info(f"Extracting text from document {document.id} ({mime_type})")

    # Use dictionary for cleaner conditional logic
    try:
        with Halo(text="Extracting text from document", spinner="dots") as spinner:
            if mime_type == "application/pdf":
                page_texts = process_pdf_to_pages(path)
            elif mime_type.startswith("image/"):
                page_texts = process_image_file(path)
            else:
                logger.warning(f"Unsupported MIME type: {mime_type}, skipping OCR")
                page_texts = [(1, "")]  # Fallback: treat as binary but no OCR

            if not page_texts:
                spinner.fail("No pages extracted")
                raise OCRProcessingError("No pages were extracted from document")
            spinner.succeed(f"Text extraction completed: {len(page_texts)} pages")
    except (OCRProcessingError, ValidationError) as e:
        logger.error(f"Text extraction failed: {e}")
        document.status = "ocr_failed"
        db.commit()
        raise

    # Use list comprehension for page creation
    pages = [
        DocumentPage(
            document_id=document.id,
            page_number=page_num,
            text=text or "",  # Ensure text is never None
            page_metadata={"source_path": path, "mime_type": mime_type},
        )
        for page_num, text in page_texts
    ]

    # Batch add pages
    logger.debug(f"Saving {len(pages)} pages to database")
    try:
        db.add_all(pages)
        document.status = "ocr_done"
        db.commit()

        # Batch refresh
        for page in pages:
            db.refresh(page)
        db.refresh(document)
        logger.info(f"Document {document.id}: {len(pages)} pages saved")
        return pages
    except SQLAlchemyError as e:
        logger.error(f"Database error saving pages: {e}")
        db.rollback()
        document.status = "error"
        db.commit()
        raise DatabaseError(f"Failed to save pages: {e}") from e
