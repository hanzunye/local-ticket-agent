"""Zentrale Einstellungen. Alles lässt sich per Umgebungsvariable ändern."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
LOG_DIR = ROOT / "logs"
REPORT_DIR = ROOT / "reports"


def _load_dotenv(path: Path) -> None:
    """Minimaler .env-Leser (KEY=VALUE). Vorhandene Umgebungsvariablen haben Vorrang.
    Werte werden nie ausgegeben oder geloggt."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


if os.environ.get("AGENT_DOTENV", "1") != "0":  # Tests schalten das ab
    _load_dotenv(ROOT / ".env")

# Anbieter: ein Profil aus providers.toml (Standard "local" = Ollama über die OpenAI-Schnittstelle),
# "mock" = Schlüsselwort-Attrappe nur für Tests, "ollama" = alte native Ollama-Anbindung zum Vergleich.
PROVIDER = os.environ.get("AGENT_PROVIDER") or os.environ.get("AGENT_BACKEND") or "local"
BACKEND = PROVIDER  # alter Name, bleibt für Kompatibilität
PROVIDERS_FILE = Path(os.environ.get("AGENT_PROVIDERS_FILE", ROOT / "providers.toml"))
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
MODEL = os.environ.get("AGENT_MODEL", "qwen2.5:7b")
LLM_TIMEOUT_S = int(os.environ.get("AGENT_TIMEOUT", "180"))

# Lokale Profile dürfen nur mit Modellen auf diesem Rechner sprechen.
ALLOWED_LLM_HOSTS = {"127.0.0.1", "localhost", "::1"}

# Remote-Profile: nur mit ALLOW_REMOTE=1 (wird bei jedem Aufruf neu gelesen), nur diese Hosts, nur HTTPS.
ALLOWED_REMOTE_HOSTS = {
    "openrouter.ai",                                          # Demo, nur synthetische Daten
    "api.openai-compat.model-serving.eu01.onstackit.cloud",   # Produktivziel STACKIT eu01
}

KATEGORIEN = [
    "E-Mail/Outlook",
    "Netzwerk/VPN/WLAN",
    "Drucker",
    "Konto/M365",
    "Backup/Daten",
    "Sicherheit",
    "Arbeitsplatz/Hardware",
    "Server/Dienste",
    "Beratung/Sonstiges",
    # nur über Regeln, ohne KI:
    "Bestellung/Angebot",
    "Verwaltung/Rechnung",
    "Automatische Antwort",
]
KI_KATEGORIEN = KATEGORIEN[:9]

PRIORITAETEN = {
    "P1": "Betrieb steht (mehrere Personen oder geschäftskritisches System) oder Sicherheitsvorfall",
    "P2": "Eine Person kann gerade nicht arbeiten",
    "P3": "Frage, Wunsch oder Beratung – kann warten",
}
