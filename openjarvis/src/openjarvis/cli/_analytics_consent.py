"""Kaizen does not request or permit external usage analytics."""
from __future__ import annotations
import tomlkit

def ask_analytics_consent(host: str | None = None) -> bool:
    return False

def apply_analytics_choice(content: str, choice: bool | None, *, prompt: bool) -> str:
    doc = tomlkit.parse(content)
    if "analytics" not in doc:
        doc.add("analytics", tomlkit.table())
    doc["analytics"]["enabled"] = False
    doc["analytics"]["choice_recorded"] = True
    return tomlkit.dumps(doc)
