# JARVIS V3.5 — Integration and Security Validation Record

**Review scope:** Source-level security hardening and CI validation. This record does not claim live Google, Meta, Windows hardware, or private credential validation.

## Shared cloud API rate limiting

The hosted API now uses an atomic Redis fixed-window counter through the Upstash Redis REST API.

- All hosted instances use the same Redis key: `jarvis:cloud:rate-limit:v1`.
- A Redis Lua script performs increment, initial expiry, and limit evaluation atomically.
- The default policy remains 20 requests per 15-minute window.
- Requests over the limit receive HTTP 429 with a `Retry-After` header.
- Redis connection, response, or configuration failures fail closed with HTTP 503; the API does not silently fall back to an instance-local counter in Vercel.
- Local development without Redis retains a process-local fallback, which is not a production abuse boundary.
- The status endpoint reports whether shared rate limiting is configured.

### Required Vercel environment variables

Configure these two values in the **jarvis-api** Vercel project for every environment that should serve cloud chat:

- `UPSTASH_REDIS_REST_URL`: the HTTPS REST endpoint from an Upstash Redis database.
- `UPSTASH_REDIS_REST_TOKEN`: the Upstash REST token with permission to execute the required Redis commands.

Keep the token in Vercel Environment Variables only. Do not commit it, put it in the dashboard bundle, or paste it into chat. Redeploy the API after configuring both values. Confirm `/api/status` reports `shared_rate_limit_configured: true`, then exercise the API across multiple deployment instances and verify the shared 429 threshold.

**Deployment gate:** Until both variables are configured, the hosted API deliberately blocks cloud chat with HTTP 503. This prevents an unprotected multi-instance deployment from being mistaken for a correctly rate-limited deployment.

## Other release gates

1. **Google OAuth:** On the owner's Windows PC, complete Desktop OAuth consent for Gmail and Calendar and run the read-only integration diagnostics. Do not send messages or create events without reviewing and approving the exact operation.
2. **WhatsApp:** Configure Meta Cloud API credentials locally and run the read-only diagnostic. Any test message requires separate approval.
3. **Windows hardware:** Run microphone, speaker, wake-word, local Ollama, screen-capture, and shutdown smoke tests on the actual target PC.
4. **Cloud deployment:** Confirm exact CORS origins and provider configuration in Vercel; verify health/status endpoints without exposing secrets.
5. **Companion pairing:** Complete a browser-to-loopback test with a locally generated token, including wrong-token and disallowed-origin rejection.
6. **CI:** Keep all backend, desktop, companion, dashboard build, and secret-scanning checks green.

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

The shared limiter implementation is source-complete, but production activation is conditional on configuring the Upstash REST URL and token in Vercel and verifying the deployed behavior. This source change alone does not certify the remaining live integrations or Windows hardware.
