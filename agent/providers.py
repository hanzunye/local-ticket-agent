"""Provider-Profile aus providers.toml.

Ein Profil beschreibt einen OpenAI-kompatiblen Modell-Endpunkt (Ollama lokal, OpenRouter,
STACKIT …). Es enthält nie einen API-Key, nur den NAMEN der Umgebungsvariable.
"""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from . import config

_FELDER = {"base_url", "model", "api_key_env", "remote", "region", "price_in", "price_out", "currency",
           "reasoning_effort", "max_tokens", "extra_body"}


@dataclass(frozen=True)
class Profile:
    name: str
    base_url: str
    model: str
    api_key_env: str = ""
    remote: bool = False
    region: str = ""
    price_in: float | None = None  # je 1 Mio. Tokens, in `currency`
    price_out: float | None = None
    currency: str = "EUR"
    reasoning_effort: str | None = None
    max_tokens: int | None = None
    extra_body: dict = field(default_factory=dict)

    @property
    def host(self) -> str:
        return urlparse(self.base_url).hostname or ""

    def api_key(self) -> str:
        """Key aus der Umgebung. Lokale Profile ohne Key bekommen einen Platzhalter (Ollama ignoriert ihn)."""
        if not self.api_key_env:
            return "lokal-ohne-key"
        key = os.environ.get(self.api_key_env, "").strip()
        if not key:
            raise ValueError(f"Profil '{self.name}': Umgebungsvariable {self.api_key_env} fehlt (.env)")
        return key

    def cost(self, tokens_in: int, tokens_out: int) -> float | None:
        """Kosten nach Listenpreis; None, wenn kein Preis hinterlegt ist."""
        if self.price_in is None or self.price_out is None:
            return None
        return (tokens_in * self.price_in + tokens_out * self.price_out) / 1_000_000


def _preis(wert) -> float | None:
    if wert in ("", None):
        return None
    return float(wert)


def load(path: Path | str | None = None) -> dict[str, Profile]:
    path = Path(path or config.PROVIDERS_FILE)
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    profile = {}
    for name, p in raw.items():
        unbekannt = set(p) - _FELDER
        if unbekannt:
            raise ValueError(f"providers.toml [{name}]: unbekannte Felder {sorted(unbekannt)}")
        if not p.get("base_url") or not p.get("model"):
            raise ValueError(f"providers.toml [{name}]: base_url und model sind Pflicht")
        if not isinstance(p.get("remote", False), bool):
            raise ValueError(f"providers.toml [{name}]: remote muss true oder false sein")
        profile[name] = Profile(
            name=name, base_url=p["base_url"].rstrip("/"), model=p["model"],
            api_key_env=p.get("api_key_env", ""), remote=p.get("remote", False), region=p.get("region", ""),
            price_in=_preis(p.get("price_in")), price_out=_preis(p.get("price_out")),
            currency=p.get("currency", "EUR"), reasoning_effort=p.get("reasoning_effort") or None,
            max_tokens=p.get("max_tokens") or None, extra_body=dict(p.get("extra_body", {})),
        )
    return profile


def get(name: str, path: Path | str | None = None) -> Profile:
    profile = load(path)
    if name not in profile:
        raise ValueError(f"Unbekannter Anbieter '{name}'. Verfügbar: {', '.join(profile)}, mock, ollama")
    return profile[name]
