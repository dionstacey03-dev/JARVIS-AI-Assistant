# JARVIS V3 — Advanced Personal AI Operating System

This document is the implementation roadmap for the V3 evolution. V3 is being delivered in small, testable phases while preserving the existing Windows desktop application and the current web/API/companion separation.

## V3 principles

- Keep the desktop assistant working while new modules are introduced.
- Use provider and capability interfaces instead of coupling features to one model.
- Default to local processing when possible; make cloud processing explicit and configurable.
- Treat memories, retrieved documents, screen content, and model output as untrusted data.
- Require confirmation for consequential actions: sending messages, deleting data, purchases, account changes, or executing desktop automation.
- Never expose arbitrary shell execution or unrestricted file access to the model.
- Do not claim an integration is connected until authentication and a real end-to-end test pass.

## Phases

### V3.0 Foundation — provider routing and architecture
- Add a provider router supporting local Ollama, OpenAI-compatible cloud endpoints, and cloud-to-local fallback.
- Keep provider credentials in environment variables; validate provider URLs.
- Add deterministic unit tests for routing and provider response handling.
- Document the supported configuration.

### V3.1 Voice reliability

Implemented in this PR:
- Run desktop microphone capture and recognition in a worker thread so the Tkinter event loop stays responsive.
- Add a single-worker speech queue for desktop replies and guard pygame playback/cleanup against overlapping callers.
- Support microphone selection with `JARVIS_MIC_DEVICE_INDEX`, bounded capture timeouts, and a Cancel control that discards the active phrase when capture returns.
- Add an Audio diagnostics screen that lists microphones and reports the configured device, recognition service, TTS service, and voice.
- Add mocked unit tests for microphone configuration, bounded capture, cancellation checks, queue ordering, and queue error recovery.

Offline recognition implemented in this PR:
- Add opt-in Vosk transcription with lazy optional dependency loading and local model caching.
- Select it with `JARVIS_STT_PROVIDER=vosk` and configure `JARVIS_VOSK_MODEL_PATH` to an extracted model directory.
- Keep Google recognition as the default; Vosk mode does not silently fall back to online transcription.
- Add an optional dependency file, diagnostics reporting, setup/privacy documentation, and mocked offline-recognition tests.

Still outstanding:
- Run manual microphone and speaker validation on the target Windows PC; automated tests cannot verify physical audio devices.
- Edge TTS remains online even when Vosk transcription is local.

### V3.2 Memory and retrieval

Implemented in the SQLite memory foundation:
- Add a versioned SQLite schema with metadata and indexes; use transaction-scoped connections.
- Import the existing JSON memory file once on first access while keeping the original file untouched.
- Store category, source/provenance, and creation/update timestamps for each memory.
- Preserve the existing key/value API and explicit-confirmation delete-all flow.
- Add local case-insensitive search plus versioned JSON export/import (including legacy JSON imports).
- Add explicit category commands: `remember preference: key = value`, `remember task: key = value`, `remember fact: key = value`, and `remember conversation_summary: key = value`.

Implemented after the initial SQLite foundation:
- Add optional per-entry expiry and automatic local purge on read.
- Add voice/desktop edit-by-key and delete-by-key commands.
- Add schema-v1-to-v2 migration and expiry validation tests.
- Add atomic backup export/import with full-file validation, duplicate/future-version rejection, overwrite protection, and recovery tests.
- Add explicit `ask using memory: ...` retrieval with category/source provenance; memory-assisted requests force local-only inference.

Remaining validation:
- Perform a restore drill with the user's real local backup file before treating backup recovery as operationally verified.

### V3.3 Agent orchestration

Implemented in the safe orchestration foundation:
- Add typed action plans with exact per-action argument allowlists.
- Keep the executor registry application-owned; arbitrary model-generated shell/code is not supported.
- Add explicit approval gates before sensitive actions.
- Add a local SQLite execution journal with sensitive argument/result redaction.
- Add bounded retries only for explicitly retry-safe actions.
- Add cooperative cancellation and bounded execution timeouts; executors must poll the supplied cancellation event.
- Route Gmail sends, Calendar event creation, WhatsApp sends, screen-vision, and OCR through registered application-owned executors after one-turn exact-detail approval.
- Route read-only Gmail snippets and Calendar event windows through registered executors without write approval; cap Gmail results and validate timezone-aware Calendar ranges.
- Add an authenticated, loopback-only read endpoint and dashboard Activity panel for redacted action history.
- Add tests for allowlists, approval-before-execution, read/write separation, redaction, retries, cancellation, timeouts, and integration routing.

Still outstanding:
- Add a richer approval queue and cancellation controls in the desktop UI; the current dashboard Activity panel is read-only.
- Add live Gmail/Calendar/WhatsApp account validation using user-owned credentials and explicit user-approved test actions.

### V3.4 Desktop intelligence

Implemented:
- Add one-shot, second-command approval before screen capture, vision analysis, or OCR.
- Save screenshots only to uniquely named temporary files and delete them after processing, including on errors.
- Restrict vision analysis to a local Ollama endpoint; reject remote hosts.
- Add optional local Tesseract OCR and manual smoke tests that prompt before capturing.
- Add tests for approval gates, temporary-file cleanup, arbitrary-file deletion protection, and remote-endpoint rejection.

Still outstanding:
- Add a visible desktop capture indicator and user-configurable permission settings.
- Validate capture behavior on the user's Windows multi-monitor/audio desktop.
- Add explicit confirmation before any future UI automation that changes or submits data.

### V3.5 Integrations

Gmail and Google Calendar local OAuth adapters implemented:
- Add Google Desktop OAuth consent with Gmail read/send and Calendar events scopes.
- Store refresh/access tokens only in the OS credential vault via keyring; fail closed when no secure backend is available.
- Add Gmail snippet listing and Calendar event listing.
- Add approval-gated email sending and calendar event creation with input validation.
- Add token refresh, disconnect/revocation, optional dependencies, and setup/privacy documentation.
- Add read-only live OAuth verification for Gmail profile and the primary Calendar.
- Add read-only Meta WhatsApp phone-number token verification and a verify integrations desktop command.
- Ensure diagnostics never send email/WhatsApp messages, create calendar events, or print credentials.

Still outstanding:
- Configure the user's Google OAuth Desktop client and complete real account consent on the target PC.
- Configure a Meta WhatsApp Cloud API token and phone-number ID on the target PC.
- Run the live diagnostic command with the user's locally stored credentials, then separately perform only user-approved test sends/event creation.
- Add richer message search/thread reading and recurring-event support only after live validation.

### V3.6 Companion and mobile access
- Add authenticated pairing, expiring sessions, and revocation.
- Keep the local companion bound to loopback unless a separately secured remote mode is designed.
- Add responsive mobile access and notifications only after authentication and transport security are verified.

### V3.7 Release hardening
- Add cross-platform unit tests where supported, Windows hardware test checklist, dependency scanning, and secret scanning.
- Add structured logs with sensitive-data redaction.
- Publish a release checklist and document known limitations.

## V3.0 configuration

| Variable | Purpose | Default |
| --- | --- | --- |
| `JARVIS_PROVIDER` | `auto`, `local`, or `cloud` | `auto` |
| `JARVIS_MODEL` | Local Ollama model | `llama3` |
| `OPENAI_API_KEY` | Cloud API key | unset |
| `OPENAI_BASE_URL` | OpenAI-compatible API base | `https://api.openai.com/v1` |
| `JARVIS_CLOUD_MODEL` | Cloud model name | `gpt-4o-mini` |

In `auto` mode, JARVIS tries cloud only when an API key is configured, then falls back to local Ollama. `local` mode never sends prompts to the cloud. `cloud` mode fails clearly if cloud credentials are missing.

## Validation

Run the full project checks:

```powershell
python -m unittest discover -s tests -v
```

The cloud provider tests use mocked HTTP responses and do not require a real API key or network access. Hardware-dependent voice, microphone, speaker, screen capture, and Ollama checks must be run on the target PC.
