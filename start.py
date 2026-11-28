#!/usr/bin/env python3
"""Production entry point for Render/Railway/Fly.io - binds to 0.0.0.0 and uses PORT env var."""

import os
import sys
from pathlib import Path

# Add backend to path
BACKEND = Path(__file__).resolve().parent / "backend"
sys.path.insert(0, str(BACKEND))

from app.main import create_app
import uvicorn

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    host = "0.0.0.0"
    print(f"Starting Planner Pencahayaan SNI on {host}:{port}")
    uvicorn.run(create_app(), host=host, port=port, log_level="info")