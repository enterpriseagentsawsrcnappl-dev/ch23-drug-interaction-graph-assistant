"""Query-routing adapter. The model only picks one template from the fixed library; it never writes graph queries.

OfflineModel is deterministic (keyword rules), used by tests and the local demo.
BedrockModel calls Amazon Bedrock through the Converse API when DRUG_MODEL_PROVIDER=bedrock.
The Bedrock branch is not exercised by the tests (no AWS credentials in CI).
"""

from __future__ import annotations

import re
from typing import Protocol

from app.config import Settings

TEMPLATES = ("targets_of", "pathways_of", "interactions_of", "compounds_for_target", "connection")
TOKEN_RE = re.compile(r"[a-z0-9]+")
STOPWORDS = frozenset({"the", "and", "for", "with", "what", "which", "does", "are", "how", "is", "of", "in", "a", "an", "to", "other"})


class RouterModel(Protocol):
    name: str

    def route(self, question: str) -> str: ...


def tokens(text: str) -> set[str]:
    return {t for t in TOKEN_RE.findall(text.lower()) if len(t) > 2 and t not in STOPWORDS}


class OfflineModel:
    name = "offline-rules-v1"

    def route(self, question: str) -> str:
        text = question.lower()
        if any(w in text for w in ("connect", "relationship", "how are", "link between")):
            return "connection"
        if "interact" in text:
            return "interactions_of"
        if "pathway" in text:
            return "pathways_of"
        if "which compound" in text or "what compounds" in text or "compounds bind" in text:
            return "compounds_for_target"
        return "targets_of"


class BedrockModel:  # pragma: no cover (needs AWS credentials)
    name = "bedrock"

    def __init__(self, settings: Settings) -> None:
        import boto3

        self._client = boto3.client("bedrock-runtime", region_name=settings.aws_region)
        self._model_id = settings.bedrock_model_id

    def route(self, question: str) -> str:
        resp = self._client.converse(
            modelId=self._model_id,
            messages=[{"role": "user", "content": [{"text": (
                f"Pick one template for this research question: {', '.join(TEMPLATES)}. "
                f"Reply with the template name only.\n\n{question}")}]}],
            inferenceConfig={"maxTokens": 20, "temperature": 0},
        )
        answer = resp["output"]["message"]["content"][0]["text"].strip().lower()
        return answer if answer in TEMPLATES else "targets_of"


def build_model(settings: Settings) -> RouterModel:
    return BedrockModel(settings) if settings.model_provider == "bedrock" else OfflineModel()
