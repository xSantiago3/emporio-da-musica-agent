"""Configuração central do projeto (lida do ambiente / arquivo .env)."""

from __future__ import annotations

import os
from datetime import date, datetime, time
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TZ = ZoneInfo("America/Campo_Grande")

# O LiteLLM lê as chaves dos provedores (OPENAI_API_KEY, GEMINI_API_KEY, ...) direto
# de os.environ, então exportamos o .env para o ambiente do processo.
load_dotenv(PROJECT_ROOT / ".env")
# Usa o mapa de preços de modelos embutido no pacote em vez de baixá-lo no import
# (evita travar a inicialização atrás de proxy/firewall corporativo).
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    llm_model: str = "openai/gpt-5.4-mini"
    # Ignorada por modelos de raciocínio que não aceitam temperatura (ex.: família GPT-5).
    llm_temperature: float = 0.2
    # Em modelos de raciocínio o limite inclui os tokens de raciocínio: deixe folga.
    llm_max_tokens: int = 4096
    # "minimal" | "low" | "medium" | "high" — só para modelos que suportam (vazio = padrão).
    llm_reasoning_effort: str | None = None
    llm_timeout_s: int = 60
    # Orçamento (aprox. em tokens) do histórico enviado ao LLM a cada turno.
    history_max_tokens: int = 6000
    # Data usada como "hoje" nas regras de prazo. None = data real.
    emporio_data_referencia: date | None = None
    # Hora fixa (HH:MM) para simulações reprodutíveis. None = hora real.
    emporio_hora_referencia: time | None = None

    raw_dir: Path = PROJECT_ROOT / "data" / "raw"
    processed_dir: Path = PROJECT_ROOT / "data" / "processed"

    @field_validator(
        "emporio_data_referencia", "emporio_hora_referencia", "llm_reasoning_effort", mode="before"
    )
    @classmethod
    def _vazio_vira_none(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v


@lru_cache
def get_settings() -> Settings:
    return Settings()


def agora() -> datetime:
    """Data/hora atual em Campo Grande.

    EMPORIO_DATA_REFERENCIA / EMPORIO_HORA_REFERENCIA substituem a data e/ou a hora reais,
    o que permite simular a operação na época dos pedidos do dataset.
    """
    now = datetime.now(TZ)
    s = get_settings()
    if s.emporio_data_referencia:
        d = s.emporio_data_referencia
        now = now.replace(year=d.year, month=d.month, day=d.day)
    if s.emporio_hora_referencia:
        h = s.emporio_hora_referencia
        now = now.replace(hour=h.hour, minute=h.minute, second=0, microsecond=0)
    return now


def hoje() -> date:
    return agora().date()
