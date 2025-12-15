"""Database connection and session management.

This module handles SQLModel database engine creation and provides
a dependency function for FastAPI to inject database sessions.
"""

from sqlmodel import Session, SQLModel, create_engine

from app.config import get_settings

settings = get_settings()

engine = create_engine(
    str(settings.DATABASE_URL),
    echo=False,  # Set to True for SQL query debugging
)


def get_db() -> Session:
    """FastAPI dependency to get a database session.

    Yields:
        Session: SQLModel database session.

    Note:
        The session is automatically closed after the request completes.
        Use this as a FastAPI dependency: `db: Session = Depends(get_db)`

    Example:
        ```python
        @app.get("/items")
        def get_items(db: Session = Depends(get_db)):
            return db.query(Item).all()
        ```
    """
    with Session(engine) as session:
        yield session


# Import all models to ensure they're registered with SQLModel metadata
# This must happen after engine creation but before create_all() is called
from app.models import Document, DocumentPage, TextChunk  # noqa: E402, F401

# Ensure all models are registered with SQLModel metadata
__all__ = ["engine", "get_db", "Document", "DocumentPage", "TextChunk"]
