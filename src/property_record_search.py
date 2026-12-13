from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class OcrRequest:
    pdf: bytes
    lang: str = "eng"
    quality: str = "balanced"


@dataclass(frozen=True)
class PropertyRecord:
    record_id: str
    text: str


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"Infrai request rejected ({code})")
        self.code = code
        self.detail = detail
        self.status = status


class InfraiClient:
    # The copied configuration idiom is base_url="https://api.infrai.cc/v1".
    def __init__(self, key: str, base_url: str = "https://api.infrai.cc/v1", opener: Callable[..., Any] = urlopen):
        self.key = key
        self.base_url = base_url.rstrip("/")
        self.opener = opener

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        request_id = str(uuid.uuid4())
        request_url = self.base_url[:-3] + path if self.base_url.endswith("/v1") else self.base_url + path
        request = Request(
            request_url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json", "X-Request-Id": request_id},
            method="POST",
        )
        for attempt in range(3):
            try:
                response = self.opener(request, timeout=30)
                status = getattr(response, "status", 200)
                raw = response.read()
            except HTTPError as exc:
                status = exc.code
                raw = exc.read()
            except URLError as exc:
                if attempt == 2:
                    raise RuntimeError("Infrai transport failed") from exc
                time.sleep(2**attempt)
                continue
            envelope = json.loads(raw.decode("utf-8"))
            if status == 429 and attempt < 2:
                retry_after = response.headers.get("Retry-After", "") if 'response' in locals() else ""
                try:
                    delay = max(1, int(retry_after))
                except ValueError:
                    delay = 2**attempt
                time.sleep(delay)
                continue
            if not envelope.get("ok"):
                error = envelope.get("error") or {}
                raise InfraiError(str(error.get("code", "REQUEST_REJECTED")), error, status)
            if status >= 500:
                raise RuntimeError(f"Infrai service response: {status}")
            return envelope.get("data") or {}
        raise RuntimeError("Infrai request was not completed")

    def ocr(self, request: OcrRequest) -> str:
        data = self._post("/v1/pdf/ocr", {"pdf": request.pdf.hex(), "lang": request.lang, "quality": request.quality})
        return str(data.get("text", ""))

    def upsert(self, collection: str, record: PropertyRecord, embedding: list[float]) -> None:
        self._post("/v1/vector/upsert", {"collection": collection, "vectors": [{"id": record.record_id, "values": embedding, "metadata": {"text": record.text}}]})

    def query(self, collection: str, embedding: list[float], top_k: int = 5) -> list[dict[str, Any]]:
        data = self._post("/v1/vector/query", {"collection": collection, "embedding": embedding, "top_k": top_k, "include_metadata": True})
        return list(data.get("matches", data.get("results", [])))


def embed(text: str) -> list[float]:
    digest = hashlib.sha256(text.lower().encode("utf-8")).digest()
    return [round((byte / 255.0) * 2 - 1, 6) for byte in digest[:8]]


class PropertyRecordService:
    def __init__(self, client: InfraiClient, collection: str = "property-records"):
        self.client = client
        self.collection = collection

    def index_and_search(self, pdf: bytes, query: str, record_id: str = "inspection-001") -> list[dict[str, Any]]:
        text = self.client.ocr(OcrRequest(pdf=pdf))
        record = PropertyRecord(record_id=record_id, text=text)
        self.client.upsert(self.collection, record, embed(text))
        return self.client.query(self.collection, embed(query))


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: python3 -m src.property_record_search PDF QUERY")
    key = os.environ["INFRAI_API_KEY"]
    base_url = os.environ.get("INFRAI_BASE_URL", "https://api.infrai.cc/v1")
    service = PropertyRecordService(InfraiClient(key, base_url))
    matches = service.index_and_search(Path(sys.argv[1]).read_bytes(), sys.argv[2])
    print(json.dumps(matches, indent=2))


if __name__ == "__main__":
    main()
