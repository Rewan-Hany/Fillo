"""Run:  python -m app.check_gemini   -> prints exactly what Gemini says about the key/model in your .env"""
import json
from pathlib import Path
try:
    from dotenv import load_dotenv; load_dotenv(Path(__file__).resolve().parents[2] / ".env")
except ImportError:
    pass
from . import llm
print(json.dumps(llm.health(), indent=2, ensure_ascii=False))
