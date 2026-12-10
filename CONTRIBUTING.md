# Contributing

This release is deliberately narrow: **Elegoo Mars 5 Ultra only**. Other printers and expanded
resin handling are roadmap work, not a reason to broaden the current settings.

## License

The project is licensed under the **Apache License 2.0**. By contributing, you agree that your
contribution is licensed under the same terms (Apache-2.0 section 5). No separate CLA is required.
Third-party tools and trademarks are excluded as described in [`NOTICE`](NOTICE).

## Before contributing

- Never contact a printer in a test. Do not add discovery, upload, start, or firmware automation.
- Do not add API keys, WiFi passwords, printer filesystem contents, or personal data.
- Do not add copyrighted manuals, source dumps, or third-party documents to this repo. Link to
  the source and record the provenance instead.

## Tests

```sh
python -m unittest discover -s tests -v
```

Changes should keep the suite green on Windows, macOS, and Linux. Use `sys.executable`, pathlib,
and the `mars5.paths` resolver; do not add `.venv/Scripts` assumptions or hard-coded drive paths.

## Quality rule

Every change must preserve the quality policy in [`QUALITY_POLICY.md`](QUALITY_POLICY.md):
minimise avoidable support artifact subject to support adequacy, fit, safety and validated slice
integrity. Never weaken a validation gate to make a print look cleaner.
