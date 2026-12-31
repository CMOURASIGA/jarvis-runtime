"""Uma habilidade local revisada, ativada explicitamente para o piloto de chat."""
from __future__ import annotations

import os
import unicodedata
from pathlib import Path

from openjarvis.core.types import Message, Role

SKILL_PATH = Path(__file__).resolve().parents[3] / "skills" / "revisao-semanal" / "SKILL.md"
MARKER = "kaizen_skill_pilot"


def select_skill(messages: list[Message]) -> str:
    if os.environ.get("KAIZEN_LOCAL_PROFILE") != "1" or os.environ.get("KAIZEN_HABILIDADES_PILOTO") != "1":
        return ""
    text = next((m.text for m in reversed(messages) if m.role == Role.USER), "")
    text = "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))
    if not any(phrase in text for phrase in ("revisao semanal", "revisar minha semana", "planejamento semanal", "planejar minha semana")):
        return ""
    try:
        from openjarvis.skills.loader import load_skill_directory
        skill = load_skill_directory(SKILL_PATH.parent)
    except (OSError, ValueError, ImportError):
        return ""
    if skill.name != "revisao-semanal" or len(skill.markdown_content) > 6000:
        return ""
    return skill.markdown_content.strip()
