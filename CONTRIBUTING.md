# Contributing

Use a disposable Compose stack when changing ingestion, incident grouping or recovery. Add regression tests for invariants such as correlation uniqueness, independent approval and verified receipt. Update the build status with runnable evidence and record architectural trade-offs in PROJECT_DECISIONS.md.

Run backend tests and the local-stack smoke test as described in [Verification](docs/verification.md). Never commit the generated .env or include credentials in diagnostics.
