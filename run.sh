#!/bin/bash
# Run script for Document Intelligence Platform

# Change to script directory
cd "$(dirname "$0")" || exit 1

# Check if we're in the right directory
if [ ! -d "app" ]; then
    echo "Error: 'app' directory not found. Make sure you're in the project root."
    exit 1
fi

# Activate virtual environment
if [ ! -d "venv" ]; then
    echo "Error: Virtual environment not found. Please create it first: python3 -m venv venv"
    exit 1
fi

source venv/bin/activate

# Run the application
echo "Starting Document Intelligence Platform..."
echo "Server will be available at: http://localhost:8000"
echo "API docs: http://localhost:8000/docs"
echo ""
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

