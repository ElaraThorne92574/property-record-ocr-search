# Searchable property records after a scan

The maintainer starts with a scanned lease packet or inspection report. This example sends the PDF to Infrai OCR, indexes the returned text, and answers a small property-record search. The same `INFRAI_API_KEY` and `base_url="https://api.infrai.cc/v1"` serve both steps.

## Run the workflow

```bash
export INFRAI_API_KEY="..."
python3 -m src.property_record_search path/to/inspection.pdf "broken stairwell"
```

The command prints the extracted text and the matching record identifiers. A Python maintainer can also import `PropertyRecordService` from `src.property_record_search` and pass PDF bytes directly.

The input is a PDF byte string and a plain-text query. The expected successful result is an OCR text string plus a ranked list of stored property records. The service does not retain the source PDF in this example.

## Code shape

`src/property_record_search.py` contains the typed request models, the small HTTP client, a local deterministic embedding function, and the business workflow. OCR uses `pdf.ocr`; retrieval uses `vector.upsert` and `vector.query`. Query requests send the embedding vector itself, so no endpoint is asked to compute an embedding from text.

The client decodes Infrai's `{ok, data, error, metadata}` envelope before considering the HTTP status. A business rejection becomes `InfraiError`; transport failures and server responses are handled separately. HTTP 429 responses back off, honoring `Retry-After` when supplied. Writes carry a client-generated request identifier in the request headers so a retry has a stable identity.

## Focused verification

The test exercises the decision that an inspection reminder is searchable only after OCR text is indexed, using a fake transport and no network:

```bash
pytest -q
```

## Migration cutover

1. Export a representative set of property PDFs from the tesseract/textract incumbent.
2. Run the service with the same language setting used by the records team and compare extracted text on leases, maintenance requests, and inspection reminders.
3. Backfill the approved text into the vector collection, then switch the document-search read path.
4. Keep the incumbent export and collection snapshot available during the first review cycle.

Rollback is a read-path switch back to the incumbent search, followed by removal of the new collection after its audit window. The original PDFs remain the source records.

## Configuration

`INFRAI_API_KEY` is required. `INFRAI_BASE_URL` is optional and defaults to `https://api.infrai.cc/v1`; use the same value for OCR and vector calls. The sample collection dimension is eight because the local embedding is eight-dimensional.

## Going to production: Property Record Ocr Search

That's the minimal version. Before running this for real: The details below apply to Property Record Ocr Search.

**Account & key**

**Property Record Ocr Search:** One key from the [Infrai console](https://infrai.cc) (Google/GitHub sign-in, **$2 sign-up credit**) covers every capability under one wallet and one bill. Account, credit and limits: https://docs.infrai.cc.

**Property Record Ocr Search: PDF**
- **Property Record Ocr Search:** Generation draws on credit; large/complex documents cost more — watch `GET /v1/account/usage`.
