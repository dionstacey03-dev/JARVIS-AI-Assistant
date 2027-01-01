# JARVIS V3.5 — Integration and Security Validation Record

**Review scope:** GitHub source review of the `main` branch and a focused hardening change on `security/v35-api-rate-limit-hardening`.

**Important:** This is a source-level review. It is not evidence that the owner's Google, Meta, Vercel, Windows, microphone, speaker, or Ollama environments have been authenticated or tested. No private credentials were requested, read, or changed.

## Completed in this review branch

### Cloud API request limiter

- Added a process-local lock around the cloud API rate-limit check, window reset, and counter increment.
- Added a concurrent-request regression test that verifies only the configured number of requests are accepted when many requests arrive simultaneously.
- Preserved the existing 20 requests per 15-minute window and HTTP 429 / Retry-After behavior.

This closes a race within one Python process. It does **not** create a distributed limit across Vercel serverless instances. Production must enforce a shared limit using an edge/WAF control or shared store (for example Redis) before relying on the request cap as an abuse or cost boundary.

## Existing safeguards confirmed by source inspection

- Cloud API requires a configured bearer token of at least 32 characters and compares it using constant-time comparison.
- API request payloads have message count and content-length bounds.
- Provider URL validation rejects embedded credentials, query strings, fragments, and non-HTTPS remote URLs; plain HTTP is limited to loopback.
- Local companion restricts its Ollama endpoint to loopback and checks the connecting peer is loopback.
- Local companion uses a long bearer token and explicit dashboard-origin allowlist.
- Gmail and Calendar OAuth credentials are stored through the OS credential vault; the code refuses a keyring backend with non-positive priority.
- Gmail and Calendar live diagnostics use read-only API calls.
- WhatsApp diagnostics use a read-only GET request.
- Sending email/WhatsApp and creating calendar events are approval-gated in the integration/action layer.
- The action journal redacts sensitive argument and result fields.

## Remaining release gates

1. **Shared cloud rate limiting:** Configure and test an edge/shared rate limiter across multiple deployed instances.
2. **Google OAuth:** On the owner's Windows PC, complete Desktop OAuth consent for Gmail and Calendar, run `verify integrations`, and confirm the reported status. Do not perform test sends or event creation without reviewing and approving the exact operation.
3. **WhatsApp:** Configure the owner's Meta Cloud API token and phone-number ID locally, run the read-only diagnostic, and verify the phone-number identity. Any test message must be separately approved.
4. **Windows hardware:** Run the documented microphone, speaker, wake-word, local Ollama, screen-capture, and shutdown smoke tests on the actual target PC.
5. **Cloud deployment:** Confirm Vercel environment variables and exact CORS origin values in the owner's Vercel project; verify deployed health/status endpoints without exposing tokens.
6. **Dependency and secret scanning:** Review current GitHub Actions results and resolve any failed or stale checks before release.
7. **Companion pairing:** Complete a real browser-to-loopback test using a locally generated token; verify wrong-token and disallowed-origin rejection.

## Validation commands

Backend security tests (from the `backend` directory):

```powershell
python -m unittest discover -s . -p 'test_*.py' -v
```

Full desktop suite (from repository root):

```powershell
python -m unittest discover -s tests -v
```

Local companion suite (from `local_companion`):

```powershell
python -m unittest -v
```

Dashboard build (from `web`):

```powershell
npm ci
npm run build
```

## Release decision

**Not yet certified production-ready.** The source contains meaningful safety controls, and this branch hardens concurrent in-process rate limiting. Release approval remains conditional on the outstanding shared-rate-limit, live-account, deployment, hardware, and CI checks above.
