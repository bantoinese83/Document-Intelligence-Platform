#!/bin/bash
# Quick start script for Document Intelligence Platform

cd "$(dirname "$0")" || exit 1

if [ ! -d "venv" ]; then
    echo "Error: Virtual environment not found. Please run: python3 -m venv venv"
    exit 1
fi

source venv/bin/activate

if [ ! -f ".env" ]; then
    echo "Warning: .env file not found. Creating from env.example..."
    cp env.example .env
    echo "Please update .env with your database credentials before running."
fi

echo "Starting Document Intelligence Platform..."
echo "Server will be available at: http://localhost:8000"
echo "API docs will be available at: http://localhost:8000/docs"
echo ""
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
