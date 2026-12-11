import os
import sys
from pathlib import Path

import pytest

# Tests lesen nie die echte .env (keine echten API-Keys in Tests)
os.environ["AGENT_DOTENV"] = "0"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def _isoliert(tmp_path, monkeypatch):
    """Jeder Test: eigenes Audit-Log, Remote aus, keine Keys aus der Shell."""
    from agent import audit

    monkeypatch.setattr(audit, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(audit, "LOG_FILE", tmp_path / "logs" / "audit.jsonl")
    for var in ("ALLOW_REMOTE", "OPENROUTER_API_KEY", "STACKIT_API_KEY", "AGENT_MODEL"):
        monkeypatch.delenv(var, raising=False)
