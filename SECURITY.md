# Security

## Scope

This release is an **offline file-preparation pipeline** for the Elegoo Mars 5 Ultra. It does not
contact a printer by default. Manual USB transfer is the only execution path.

## Printer threat model

Consumer resin printers, including the Mars 5 Ultra, have exposed unauthenticated HTTP/SDCP
services. Captures show filesystem and WiFi credential exposure on some firmware. If WiFi is ever
reopened:

- put the printer on an isolated LAN with no internet and no port forwarding;
- never expose port 3000/3030 to the public internet;
- treat the printer as untrusted;
- do not automate firmware flashing;
- do not put WiFi credentials, printer filesystem contents or API keys in logs, artifacts, or the
  repository.

The optional read-only SDCP adapter is not run by the default workflow.

## Local intake GUI

`mars5-intake` binds to `127.0.0.1:8765` by default and has **no authentication**. Do not bind it
to `0.0.0.0` or expose it to a network. It accepts a single file up to 100 MB, writes it under
`MARS5_HOME/inbox`, and never executes the file. The UI is a local operator tool.

## Third-party tools

Encrust and UVtools are downloaded by the installer from their official GitHub releases and
verified against pinned SHA-256 digests in `install.sh`/`install.ps1`. They are not bundled in
this repository. Review their licenses and release notes before redistributing them.

## Secrets

- No API keys, WiFi passwords, tokens, or `.env` files are stored in the repository.
- The approval secret is generated under `MARS5_HOME` and is never committed.
- Cloud image consent is recorded per job; no image is uploaded by the pipeline itself.
- Report a security issue privately to the repository owner; do not open a public issue containing
  a printer credential or a live token.
