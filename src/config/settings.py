from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from dotenv import load_dotenv

load_dotenv()


def _normalize_database_url(raw_url: str) -> str:
    """Garante o uso do driver psycopg v3 para URLs PostgreSQL do Supabase."""
    url = raw_url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://") and "+psycopg" not in url:
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def _read_streamlit_secrets() -> dict[str, Any]:
    """Lê st.secrets com segurança mesmo quando executado fora do runtime Streamlit (CLI/pytest)."""
    try:
        import streamlit as st

        # Acessa de forma segura; lança FileNotFoundError/KeyError se não houver secrets.toml
        return dict(st.secrets)
    except Exception:
        return {}


@dataclass(frozen=True)
class Settings:
    app_name: str = "TechFix ERP"
    app_subtitle: str = "Assistência Técnica de Informática e Eletrônicos"
    database_url: str = "sqlite:///./techfix_dev.db"
    admin_emails: tuple[str, ...] = field(default_factory=tuple)
    dev_auth_bypass: bool = False
    is_streamlit_cloud: bool = False

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")

    @property
    def is_supabase_pooler(self) -> bool:
        return "pooler.supabase.com" in self.database_url or ":6543/" in self.database_url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    secrets = _read_streamlit_secrets()
    db_section = secrets.get("database", {}) if isinstance(secrets, dict) else {}
    app_section = secrets.get("app", {}) if isinstance(secrets, dict) else {}

    raw_db_url = (
        (db_section.get("url") if hasattr(db_section, "get") else None)
        or os.getenv("DATABASE_URL")
        or "sqlite:///./techfix_dev.db"
    )
    database_url = _normalize_database_url(str(raw_db_url))

    # Admin emails: combina secrets + env
    raw_admins: list[str] = []
    if hasattr(app_section, "get") and app_section.get("admin_emails"):
        raw_admins.extend(list(app_section.get("admin_emails")))
    env_admins = os.getenv("ADMIN_EMAILS", "")
    if env_admins:
        raw_admins.extend([e.strip() for e in env_admins.split(",") if e.strip()])
    admin_emails = tuple(sorted({e.strip().lower() for e in raw_admins if e.strip()}))

    # Detecta ambiente Streamlit Community Cloud (nunca permite dev bypass em nuvem)
    is_cloud = bool(os.getenv("STREAMLIT_SHARING_MODE") or os.getenv("IS_STREAMLIT_CLOUD"))

    raw_bypass = (
        app_section.get("dev_auth_bypass")
        if hasattr(app_section, "get") and "dev_auth_bypass" in app_section
        else os.getenv("DEV_AUTH_BYPASS", "false").lower() in {"1", "true", "yes"}
    )
    dev_auth_bypass = bool(raw_bypass) and not is_cloud

    return Settings(
        database_url=database_url,
        admin_emails=admin_emails,
        dev_auth_bypass=dev_auth_bypass,
        is_streamlit_cloud=is_cloud,
    )
