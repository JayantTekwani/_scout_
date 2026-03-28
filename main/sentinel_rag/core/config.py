"""
SCOUT Configuration
Central config file for all system parameters.
Updated for CAPS consistency and Local Embeddings.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")
load_dotenv(ROOT_DIR / ".env.local", override=True)


def _first_env(*keys: str, default: str = "") -> str:
    for key in keys:
        val = os.getenv(key)
        if val is not None and str(val).strip():
            return str(val).strip().strip('"').strip("'")
    return default

@dataclass
class SentinelConfig:
    # --- INFRASTRUCTURE (CAPS FOR CONSISTENCY) ---
    # Sabse pehle API Key ko CAPS mein define karo
    GROQ_API_KEY: str = field(default_factory=lambda: _first_env("GROQ_API_KEY", "SCOUT_GROQ_API_KEY", default=""))
    
    # Blazing fast Groq Inference (env-overridable; cheaper default to reduce TPD burn)
    LLM_MODEL: str = field(default_factory=lambda: _first_env("SCOUT_LLM_MODEL", default="llama-3.1-8b-instant"))
    GROQ_BASE_URL: str = "https://api.groq.com/groq/v1"
    LLM_PROVIDER: str = field(default_factory=lambda: _first_env("SCOUT_LLM_PROVIDER", default="groq").lower())
    OLLAMA_MODEL: str = field(default_factory=lambda: _first_env("SCOUT_OLLAMA_MODEL", default="llama3.1:8b"))
    OLLAMA_BASE_URL: str = field(default_factory=lambda: _first_env("SCOUT_OLLAMA_BASE_URL", default="http://127.0.0.1:11434"))

    # --- EMBEDDINGS (LOCAL & FREE) ---
    # Note: We are using HuggingFace locally to keep Dell's data private
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"

    # --- RETRIEVAL PARAMETERS ---
    TOP_K_RETRIEVE: int = int(_first_env("SCOUT_TOP_K_RETRIEVE", default="24"))
    TOP_K_RERANK: int = int(_first_env("SCOUT_TOP_K_RERANK", default="8"))
    CHUNK_SIZE: int = int(_first_env("SCOUT_CHUNK_SIZE", default="1100"))
    CHUNK_OVERLAP: int = int(_first_env("SCOUT_CHUNK_OVERLAP", default="180"))

    # FAISS index path
    INDEX_PATH: str = "./sentinel_index"

    # Access levels & Intent
    ACCESS_LEVELS: list = field(default_factory=lambda: [1, 2, 3, 4, 5])
    INTENT_LABELS: list = field(default_factory=lambda: ["support", "technical"])

# Create the Global Config Object
CONFIG = SentinelConfig()
