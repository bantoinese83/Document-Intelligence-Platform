# Document Intelligence Platform

An AI-enabled document intelligence backend using FastAPI, OCR, embeddings, and vector search. This system can process PDFs and images, extract text via OCR, generate embeddings, and perform semantic search over the document corpus.

**Repository**: [https://github.com/bantoinese83/Document-Intelligence-Platform](https://github.com/bantoinese83/Document-Intelligence-Platform)

> 📖 **Use Cases**: See [USE_CASES.md](USE_CASES.md) for detailed examples of how to use this platform in various industries and scenarios.

## Features

- **Document Upload**: Upload PDFs and images via REST API
- **OCR Processing**: Automatic text extraction using Tesseract OCR
- **Embedding Generation**: Convert text chunks to vector embeddings using SentenceTransformers
- **Vector Search**: Semantic search over documents using pgvector
- **RESTful API**: FastAPI-based API with automatic documentation

## Prerequisites

1. **Python 3.10+**
2. **PostgreSQL 12+** with **pgvector** extension
3. **Tesseract OCR** installed on your system
4. **Ruff** (included in requirements) for code linting and formatting

### Installing Tesseract

**macOS:**
```bash
brew install tesseract
```

**Ubuntu/Debian:**
```bash
sudo apt-get install tesseract-ocr
```

**Windows:**
Download and install from [GitHub](https://github.com/UB-Mannheim/tesseract/wiki)

## Setup

1. **Clone and navigate to the project:**
```bash
cd dip-upwork
```

2. **Activate virtual environment:**
```bash
source venv/bin/activate  # On macOS/Linux
# or
venv\Scripts\activate  # On Windows
```

3. **Install dependencies:**
```bash
pip install -r requirements.txt
```

4. **Set up PostgreSQL database:**

**Install pgvector extension:**

First, install the pgvector extension for your PostgreSQL version:

**macOS (Homebrew):**
```bash
# For PostgreSQL 15
brew install pgvector

# If pgvector is not available for your PostgreSQL version, build from source:
git clone --branch v0.8.1 https://github.com/pgvector/pgvector.git
cd pgvector
make
make install PG_CONFIG=/opt/homebrew/opt/postgresql@15/bin/pg_config
```

**Ubuntu/Debian:**
```bash
sudo apt-get install postgresql-15-pgvector
```

**Or build from source:**
```bash
git clone --branch v0.8.1 https://github.com/pgvector/pgvector.git
cd pgvector
make
sudo make install
```

**Create database and enable extension:**

```sql
CREATE DATABASE docdb;
\c docdb
CREATE EXTENSION vector;
```

**Verify installation:**
```sql
\dx vector
```

5. **Configure environment variables:**

Copy `.env.example` to `.env` and update with your database credentials:

```bash
cp .env.example .env
```

Edit `.env` and set your `DATABASE_URL`:
```
DATABASE_URL=postgresql+psycopg2://username:password@localhost:5432/docdb
```

If Tesseract is not in your PATH, also set `TESSERACT_CMD`:
```
TESSERACT_CMD=/usr/local/bin/tesseract
```

6. **Create database indexes (optional but recommended):**

After running the application once to create tables, you can create an index on the embedding column for better search performance:

```sql
CREATE INDEX ON text_chunks USING ivfflat (embedding vector_cosine_ops);
```

## Running the Application

**Important:** Make sure you're in the project root directory (`/Users/Admin/Desktop/dip-upwork`) before running the application.

**Option 1: Using the run script (recommended):**
```bash
cd /Users/Admin/Desktop/dip-upwork
./run.sh
```

**Option 2: Using uvicorn directly:**
```bash
cd /Users/Admin/Desktop/dip-upwork
source venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Option 3: Using Python module:**
```bash
cd /Users/Admin/Desktop/dip-upwork
source venv/bin/activate
python -m app.main
```

**Option 4: Using the enhanced start script:**
```bash
cd /Users/Admin/Desktop/dip-upwork
./start_server.sh
```

**Troubleshooting:**

If you get `ModuleNotFoundError: No module named 'app'`:
- Make sure you're in the project root directory (`/Users/Admin/Desktop/dip-upwork`)
- Don't run from subdirectories like `/tmp/pgvector`
- Verify with: `pwd` (should show `/Users/Admin/Desktop/dip-upwork`)
- Check that `app/` directory exists: `ls -la app/`

The API will be available at:
- **API**: http://localhost:8000
- **Interactive Docs**: http://localhost:8000/docs
- **Alternative Docs**: http://localhost:8000/redoc

## API Endpoints

### Upload Document

Upload a PDF or image file for processing.

**Endpoint:** `POST /api/v1/documents`

**Request:**
- Content-Type: `multipart/form-data`
- Body: File upload (PDF, PNG, JPG, JPEG, TIFF, BMP, GIF)
- Max file size: 100MB

**Response:** `200 OK`
```json
{
  "id": 1,
  "filename": "document.pdf",
  "mime_type": "application/pdf",
  "status": "indexed",
  "pages_count": 5
}
```

**Example:**
```bash
curl -X POST "http://localhost:8000/api/v1/documents" \
  -F "file=@document.pdf"
```

**Status Values:**
- `ingested`: File saved, processing started
- `ocr_done`: OCR completed, pages extracted
- `indexed`: Text chunked and embeddings generated
- `ocr_failed`: OCR processing failed
- `indexing_failed`: Embedding/indexing failed
- `error`: General error occurred

### Get Document

Retrieve document information by ID.

**Endpoint:** `GET /api/v1/documents/{document_id}`

**Path Parameters:**
- `document_id` (integer, required): Document ID (must be > 0)

**Response:** `200 OK`
```json
{
  "id": 1,
  "filename": "document.pdf",
  "mime_type": "application/pdf",
  "status": "indexed",
  "pages_count": 5
}
```

**Error Responses:**
- `400 Bad Request`: Invalid document ID
- `404 Not Found`: Document not found
- `500 Internal Server Error`: Database error

**Example:**
```bash
curl "http://localhost:8000/api/v1/documents/1"
```

### Search Documents

Perform semantic search over indexed document chunks.

**Endpoint:** `GET /api/v1/search`

**Query Parameters:**
- `q` (string, required): Search query (1-1000 characters)
- `k` (integer, optional): Number of results (1-50, default: 10)

**Response:** `200 OK`
```json
{
  "query": "artificial intelligence",
  "results": [
    {
      "document_id": 1,
      "page_number": 3,
      "chunk_id": 45,
      "score": 0.123,
      "text": "Artificial intelligence is transforming...",
      "metadata": {
        "filename": "document.pdf",
        "page_number": 3
      }
    }
  ]
}
```

**Note:** Lower `score` values indicate higher similarity (cosine distance).

**Example:**
```bash
curl "http://localhost:8000/api/v1/search?q=artificial+intelligence&k=5"
```

## Project Structure

```
dip-upwork/
├── app/
│   ├── __init__.py              # Package initialization
│   ├── main.py                  # FastAPI application, routes, and exception handlers
│   ├── config.py                # Application settings and configuration
│   ├── database.py              # SQLModel engine and session management
│   ├── models.py                # SQLModel database models (Document, DocumentPage, TextChunk)
│   ├── schemas.py               # Pydantic schemas for API validation
│   ├── pipeline.py              # Document ingestion pipeline orchestration
│   ├── logger.py                # Loguru logger configuration
│   ├── exceptions.py             # Custom exception classes
│   └── services/
│       ├── __init__.py
│       ├── ingestion.py         # File upload, storage, and document record creation
│       ├── ocr.py               # OCR processing for PDFs and images
│       ├── nlp.py               # Text chunking and embedding generation
│       └── search.py            # Semantic search using vector similarity
├── data/
│   └── storage/                 # Local file storage (uploaded documents)
├── requirements.txt             # Python dependencies
├── .env.example                 # Environment variables template
├── .env                         # Environment variables (not in git)
├── run.sh                       # Quick start script
├── start_server.sh              # Enhanced start script with checks
├── pyproject.toml               # Ruff configuration
└── README.md                    # This file
```

### Module Documentation

- **`app/main.py`**: FastAPI application with API endpoints, exception handlers, and lifespan management
- **`app/config.py`**: Settings management using Pydantic Settings with environment variable support
- **`app/database.py`**: Database connection and session dependency injection
- **`app/models.py`**: SQLModel table definitions with relationships and pgvector support
- **`app/schemas.py`**: Pydantic models for API request/response validation
- **`app/pipeline.py`**: Orchestrates the complete document processing workflow
- **`app/services/ingestion.py`**: Handles file uploads and document record creation
- **`app/services/ocr.py`**: OCR processing using Tesseract for PDFs and images
- **`app/services/nlp.py`**: Text chunking and embedding generation using SentenceTransformers
- **`app/services/search.py`**: Semantic search implementation using pgvector cosine distance

## Code Quality

This project uses **Ruff** for linting and formatting. To check and fix code issues:

```bash
# Check for issues
ruff check app/

# Auto-fix issues
ruff check app/ --fix

# Format code
ruff format app/
```

## Documentation

### Code Documentation

All modules, classes, and functions include comprehensive docstrings following Google-style format:

- **Module docstrings**: Describe the purpose and functionality of each module
- **Class docstrings**: Document attributes, relationships, and usage examples
- **Function docstrings**: Include Args, Returns, Raises, and Examples sections

### API Documentation

Interactive API documentation is automatically generated by FastAPI:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

Both interfaces provide:
- Complete API endpoint documentation
- Request/response schemas
- Try-it-out functionality
- Authentication information (when configured)

## Production Considerations

For production deployment, consider:

1. **Database Migrations**: Use Alembic for proper database migrations instead of `Base.metadata.create_all()`
2. **Authentication**: Add API key or OAuth2 authentication
3. **File Storage**: Replace local storage with S3 or similar cloud storage
4. **Rate Limiting**: Add rate limiting middleware
5. **Error Handling**: Enhanced error handling and logging
6. **Monitoring**: Add observability (logging, metrics, tracing)
7. **CORS**: Restrict CORS origins to your frontend domain
8. **Vector Index**: Tune pgvector index parameters for your data size
9. **Model Management**: Consider model lifecycle management for embeddings
10. **Async Processing**: Move OCR and embedding to background tasks for large files

## License

MIT

