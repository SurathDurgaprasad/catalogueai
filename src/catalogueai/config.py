"""Runtime configuration. Values come from environment variables only."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

DEFAULT_WHATSAPP_NUMBER = "+91 90000 00001"  # PLACEHOLDER, not a real number: set CATALOGUEAI_WHATSAPP_NUMBER
DEFAULT_BUSINESS_NAME = "Sahara Kitchenware (Sample)"  # invented business


@dataclass
class Config:
    business_name: str = DEFAULT_BUSINESS_NAME
    whatsapp_number: str = DEFAULT_WHATSAPP_NUMBER
    contact_email: str = "sales@example.com"
    currency_label: str = "Rs."

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Config":
        env = os.environ if env is None else env
        return cls(
            business_name=env.get("CATALOGUEAI_BUSINESS_NAME") or DEFAULT_BUSINESS_NAME,
            whatsapp_number=env.get("CATALOGUEAI_WHATSAPP_NUMBER") or DEFAULT_WHATSAPP_NUMBER,
            contact_email=env.get("CATALOGUEAI_CONTACT_EMAIL") or "sales@example.com",
        )
