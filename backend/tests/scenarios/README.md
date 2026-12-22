# Approval boundary test scenarios

English | [한국어](README.ko.md)

These auxiliary scenarios compare approval and rejection under the same conditions. They begin with a fictional exhibition and a prepared proposal immediately before approval. They do not test the full flow of conversation collection, relationship memory, and proposal creation.

```bash
.venv/bin/python -m mindy.harness.run tests/scenarios/approval_accepted.yaml
.venv/bin/python -m mindy.harness.run tests/scenarios/approval_denied.yaml
```

Both runs check that no booking or calendar event exists before approval. Approval should produce one of each; rejection should produce zero. Each run clears its corresponding folder under `data/runs/`, so copy any results you want to keep first.
