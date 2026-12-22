# Contributing

```bash
cd backend && pip install -r requirements-dev.txt && pytest
cd frontend && npm ci && npm test && npm run build
```

- Never commit a photo of a real person. Rendered wounds come from `backend/app/evidence/phantom.py`.
- A change to a rule or a limit needs its source, a test, and a new `RULES_VERSION`.
- Choose model settings on the development photos only. Say so if the test photos were looked at again.
- Numbers in the README come from `ml/artifacts`. Update them with `python tools/results_table.py`.
