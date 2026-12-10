"""Explicit read-only bridge to the user's local app settings. Never auto-discover keys."""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
import json
import re
import os


@dataclass
class LocalAppSettings:
    root: Path
    model: str
    api_key: str = field(repr=False)
    credential_source: str = "saved"

    def public(self):
        return {"root":str(self.root), "provider":"openai", "model":self.model,
                "credential_present":bool(self.api_key), "credential_source":self.credential_source, "credential_handling":"read_only_in_memory_no_copy"}


def load_local_app_settings(root, *, credential_source="saved"):
    if credential_source not in {"saved", "environment"}:
        raise ValueError("Explicit saved or environment credential source required")
    root = Path(root).expanduser().resolve()
    # Read only the two explicit files; no original modules are imported/executed.
    try:
        policy = (root/"configs"/"policies"/"model_policy.yaml").read_text(encoding="utf-8-sig")
        credentials = json.loads((root/"credentials.json").read_text(encoding="utf-8-sig")) if credential_source == "saved" else {}
    except (OSError, ValueError):
        raise ValueError("Local app settings unavailable or invalid; no credential values logged") from None
    high = re.search(r"(?ms)^high_cost:\s*\n(.*?)(?=^\S|\Z)", policy)
    fields = {}
    if high:
        for match in re.finditer(r"^  (provider|api|model):\s*([^\r\n#]+)", high.group(1), re.M):
            fields[match.group(1)] = match.group(2).strip().strip("\"'")
    if fields.get("provider") != "openai" or fields.get("api") != "responses" or not fields.get("model"):
        raise ValueError("An explicit OpenAI Responses high-cost policy is required")
    key = os.getenv("OPENAI_API_KEY") if credential_source == "environment" else (credentials.get("openai_api_key") if isinstance(credentials, dict) else None)
    if not isinstance(key, str) or not key.strip():
        raise ValueError("No OpenAI API key in the explicitly selected credential source")
    return LocalAppSettings(root=root, model=fields["model"], api_key=key.strip(),credential_source=credential_source)
