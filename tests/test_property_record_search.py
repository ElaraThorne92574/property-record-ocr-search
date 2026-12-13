from property_record_search import OcrRequest, PropertyRecordService


class FakeClient:
    def __init__(self):
        self.indexed = []

    def ocr(self, request: OcrRequest) -> str:
        return "Inspection reminder: repair the broken stairwell light."

    def upsert(self, collection, record, embedding):
        self.indexed.append((collection, record, embedding))

    def query(self, collection, embedding, top_k=5):
        return [{"id": self.indexed[0][1].record_id, "metadata": {"text": self.indexed[0][1].text}}]


def test_inspection_reminder_is_indexed_before_search():
    client = FakeClient()
    matches = PropertyRecordService(client).index_and_search(b"scan", "stairwell")

    assert matches[0]["id"] == "inspection-001"
    assert client.indexed[0][1].text.startswith("Inspection reminder")
