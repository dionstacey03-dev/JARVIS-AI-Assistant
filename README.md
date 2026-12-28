# JARVIS — Desktop AI Voice Assistant

JARVIS is a local-first Windows desktop assistant built with Python. It combines a Tkinter command center, voice input, wake-word activation, desktop actions, persistent local memory, screen capture, Ollama-powered answers, and neural text-to-speech.

## Features

- Desktop command center with typed requests, activity history, quick actions, and a live clock
- Optional hands-free wake-word mode ("Hey Jarvis", "Okay Jarvis")
- Common Windows application and website launching
- Read-only Windows startup-app inventory (names only; no changes)
- Read-only local network status (active adapters and local IP addresses)
- Google and YouTube search shortcuts
- User-defined command aliases for supported built-in actions
- Structured local SQLite memory with categories, search, optional expiry, and versioned backups
- Optional local AI responses through Ollama
- Read-only report of the processes currently using the most CPU
- Read-only top memory-using process report
- Local Ollama service and configured-model status check
- Read-only microphone and output-device inventory
- Read-only local Ollama model inventory and disk-size total
- Screen capture and image analysis with an Ollama vision model
- Neural text-to-speech through Edge TTS

## Requirements

- Windows 10 or 11
- Python 3.11 or newer
- A working microphone for voice features
- Internet access for Google speech recognition and Edge TTS
- [Ollama](https://ollama.com) for AI answers and screen-image analysis

Tkinter is included with most standard Windows Python installations. PyAudio may require a compatible prebuilt wheel on some Windows/Python combinations.

## Installation

Open PowerShell in the project directory:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Install the default local language model:

```powershell
ollama pull llama3
```

For screen-image analysis, also install the default vision model:

```powershell
ollama pull llava
```

Make sure the Ollama application/service is running before asking open-ended AI questions.

## Input command history

Use the Up and Down arrow keys in the command input to recall commands submitted during the current desktop session. History is in-memory only, capped at 50 entries, and never written to disk. If you start recalling while typing a draft, Down restores that draft.

## Run JARVIS

Start the desktop command center:

```powershell
python jarvis.py
```

Run setup diagnostics before launching JARVIS:

```powershell
python jarvis.py --diagnostics
```

This checks software availability only; it does not test physical audio devices or whether a local model is running.

Start hands-free wake-word mode:

```powershell
python jarvis.py --voice
```

## Configuration

Set a different installed Ollama language model in PowerShell:

```powershell
$env:JARVIS_MODEL = "llama3.2"
```

Set a different vision model:

```powershell
$env:JARVIS_VISION_MODEL = "llava"
```

Set a different Edge TTS voice:

```powershell
$env:JARVIS_VOICE = "en-US-GuyNeural"
```

## Command help

Type or say `help`, `commands`, `list commands`, or `what can you do`
to see a concise list of built-in capabilities.

## Copying responses

Use the **Copy latest** control in the activity header to copy only the most recent JARVIS response to the system clipboard.

## Accessibility

Adjust transcript and command-input text size using **A−** and **A+**. Keyboard shortcuts: Ctrl+- to decrease, Ctrl++ or Ctrl+= to increase, and Ctrl+0 to reset. Text scaling is session-only and does not change Windows display scaling.

## Optional offline speech recognition (Vosk)

Google speech recognition remains the default. To keep voice input local, install the optional Vosk dependency:

```powershell
pip install -r requirements-voice-offline.txt
```

Download a Vosk language model from [the official Vosk model list](https://alphacephei.com/vosk/models), extract it to a folder on your PC, then set the provider and model directory in PowerShell before launching JARVIS:

```powershell
$env:JARVIS_STT_PROVIDER = "vosk"
$env:JARVIS_VOSK_MODEL_PATH = "C:\Users\YourUser\Models\vosk-model-small-en-us-0.15"
python jarvis.py
```

Use the actual path of the extracted model folder. The model is loaded locally and cached for subsequent voice commands. If the Vosk package or model is missing, JARVIS reports the configuration error and does **not** silently send audio to Google.

To return to the existing online recognizer:

```powershell
$env:JARVIS_STT_PROVIDER = "google"
```

The Audio diagnostics panel identifies the selected recognition provider and whether the configured model directory exists. Vosk makes speech recognition offline; Edge TTS remains an online service for spoken replies.

## Example commands

- "Open YouTube", "Open Calculator", "Open File Explorer"
- "Search Google for Python tutorials"
- "Search YouTube for Python programming"
- "Create alias coding time for what time is it"
- "List aliases", "Remove alias coding time"
- "What time is it?", "What is the date?", "System uptime"
- "My name is [name]", "What is my name?"
- "Remember that [information]", "What do you remember?", "Search memories for ...", "Edit memory key = value", "Forget memory key"
- "Analyze my screen" then "confirm screen analysis"; "Read my screen" then "confirm screen OCR"; "Disk space", "Storage status", "Top processes"
- "Startup apps", "Which apps start with Windows?", "Ollama status", "Audio devices", "Ollama model storage"
- "Goodbye"

## Privacy and limitations

- Memories are stored locally in SQLite at `data/memory.sqlite3`; the legacy `data/memory.json` file is imported once on first access. The entire `data/` folder is excluded from Git.
- Speech recognition defaults to Google's online service. With `JARVIS_STT_PROVIDER=vosk` and a local model, wake-word and command transcription run locally; audio is not sent to Google.
- Edge TTS sends response text to Microsoft's online speech service, including when Vosk recognition is selected.
- Ollama language and vision inference run locally after the models are downloaded.
- Screen capture requires an explicit second-command confirmation. Images are held in a unique temporary file, processed only by a local Ollama endpoint, and deleted after analysis. Remote Ollama hosts are rejected. OCR also runs locally after confirmation.

## Development checks

Run the test suite with:

```powershell
python -m unittest discover -s tests -v
```

## Manual Windows hardware validation

Automated CI deliberately avoids accessing a real microphone, speaker, desktop session, or local Ollama service. Before treating a machine-specific setup as fully verified, run these checks on the target Windows PC:

1. Activate the virtual environment and run `python jarvis.py`; confirm the command-center window opens.
2. Submit `what time is it` and `open calculator`; confirm the response and application launch.
3. Toggle Voice responses off and on; confirm typed requests still work in both states.
4. Click Listen, speak a short sentence, and confirm the recognized request appears in the activity log.
5. Submit `my name is Test User`, then `what is my name`; confirm the saved value is recalled. Remove it with `forget my name` or `forget memory name` afterward.
6. Start `python jarvis.py --voice`, say `Hey Jarvis`, and confirm it listens for a command after the wake phrase.
7. With Ollama running and the configured model pulled, ask a general question; then stop Ollama and confirm JARVIS displays a helpful fallback instead of crashing.
8. Say `analyze my screen`, review the consent prompt, then say `confirm screen analysis` with Ollama and the configured vision model running. Confirm the screenshot is removed after the response.
9. Close the desktop window while idle and confirm the process exits cleanly.

Screen capture and cloud speech/TTS services can expose on-screen or spoken content to local or external services as described in the Privacy section above. Only run those checks when appropriate.


## JARVIS V2 foundations

The V2 upgrade adds bounded local conversation history, a conservative action planner,
integration readiness reporting, an opt-in WhatsApp Cloud API sender, and read-only
system metrics.

### Local conversation history

Conversation turns are stored in `data/conversation.json` (ignored by Git), capped at
40 turns and 4,000 characters per turn. This file is local user data; do not commit it.

### Action approval and safety

`orchestrator.py` provides typed, allow-listed action plans, approval gates, and a local SQLite execution journal. Sensitive argument/result fields are redacted at rest. Retries are limited to explicitly retry-safe actions; timeouts use cooperative cancellation. Unknown actions are rejected; there is no arbitrary shell execution tool exposed by the planner.

### Optional integrations

- WhatsApp: configure `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, and optionally
  `WHATSAPP_API_VERSION`. In desktop/voice mode, `send whatsapp to +94771234567 message ...` previews the exact message and requires `confirm send whatsapp` as the next command.
- Gmail and Google Calendar: install `requirements-google.txt`, configure a Google Cloud OAuth Desktop client using `GOOGLE_OAUTH_CLIENT_ID` and `GOOGLE_OAUTH_CLIENT_SECRET`, then use the local OAuth helpers in `google_integrations.py`. Gmail message snippets and Calendar events are read through user-consented scopes; sending email and creating events require explicit approval.
- No secrets belong in source files or committed configuration.

### System metrics

Use `system_monitor.get_system_snapshot()` for read-only CPU, memory, platform, and
battery telemetry. Metrics are local and are not transmitted.

### V2 tests

Run:

```powershell
python -m unittest discover -s tests -v
```



## Memory privacy controls

JARVIS now supports explicit local memory management commands:

- "Show my memories" or "List my memories" to view saved items.
- "Forget my name" to remove the saved name.
- "Forget my last memory" to remove the last item saved with "Remember that ...".
- "Forget all memories" to request deletion of the entire memory store.

Deleting all memories requires a second, exact confirmation: "Confirm delete all memories".
The confirmation is valid for the next request only; any other command cancels the pending
deletion. "Cancel" also cancels it. Memory deletion clears the SQLite memory store at `data/memory.sqlite3`; the legacy JSON import file is left untouched after migration. It does not clear the separate conversation history in `data/conversation.json`.


## Conversation history controls

JARVIS can inspect and clear its bounded local conversation history:

- "Show recent conversation" displays up to the last 10 saved turns.
- "Clear conversation history" starts a deletion request.
- Confirm with "confirm clear conversation history" to clear `data/conversation.json`.
- Say "cancel" or send another command to cancel the pending deletion.

Clearing conversation history does not delete saved personal memories in
`data/memory.json`. The confirmation applies to the next request only.


## Persistent desktop preferences

The desktop command center remembers whether **Voice responses** is enabled.
The preference is stored locally in `data/settings.json` and restored on the
next launch. If the settings file is missing or invalid, JARVIS uses the
default setting (voice responses enabled).

This file contains app preferences, not conversation history or personal
memories, and is excluded from Git with the local `data/` directory.


## Custom command aliases

Create a shortcut for a supported built-in command:

```text
Create alias coding time for what time is it
Create alias open my editor for open notepad
List aliases
Remove alias coding time
```

Aliases are stored locally in `data/command_aliases.json`, which is ignored by Git.
Targets are restricted to existing built-in app/site launch, time/date, system/battery,
screen-analysis, and web-search commands. Arbitrary shell commands and unknown targets
are not accepted. Up to 50 aliases are supported.


## Export conversation history

Type or say `export conversation history` to create a timestamped JSON backup of your saved local conversation turns. The export is written under `data/exports/` and stays on this computer; it is not uploaded. Treat the backup as private because it may contain personal conversation content.


## Windows startup inventory

Ask JARVIS "startup apps" to list named entries from the current-user and
machine-wide Windows Run registry keys. The report is read-only and displays entry
names only; it does not reveal registry command strings, launch anything, or modify
startup settings. It is available on Windows only.


## Top CPU processes

Ask **"Top CPU processes"** to see the three processes using the most CPU during
a brief local sampling window. JARVIS reads process names and CPU usage only;
it does not terminate, pause, or change processes. Some protected processes may
be omitted if Windows denies access.


## Structured SQLite memory (V3.2 foundation)

JARVIS keeps memory on this computer in `data/memory.sqlite3`. Existing `data/memory.json` values are imported once, without deleting or rewriting the original JSON file. The store keeps a category, source/provenance, and timestamps for each entry. Supported categories are `fact`, `preference`, `task`, and `conversation_summary` (plus `general` for legacy entries).

Examples:

```text
Remember preference: favorite_editor = Visual Studio Code
Remember task: next_project = Finish JARVIS V3
Remember fact: preferred_language = Python
Search memories for editor
Edit memory favorite_editor = VS Code Insiders
Forget memory favorite_editor
Show my memories
```

Memory backups can be created and restored by the local Python API: `memory.export_memory(path)` and `memory.import_memory(path)`. Exports are atomic, versioned JSON and retain category, provenance, timestamps, and expiry. Imports validate the complete file before writing, reject duplicate keys and unsupported future schemas, and preserve existing records unless `overwrite=True` is explicitly passed. Memory search runs locally and does not send saved data to an AI provider. The existing explicit confirmation remains required before deleting every saved memory.


Memory entries may be assigned an expiry through the local Python API using `remember(..., expires_in_days=30)`. Entries without an explicit expiry are retained until the user deletes them. Expired entries are purged when memory is read. Use `edit memory key = new value` and `forget memory key` for direct desktop/voice management.


## Gmail and Google Calendar (optional local OAuth)

1. Create an OAuth Client ID of type **Desktop app** in Google Cloud Console and enable the Gmail API and Google Calendar API.
2. Install the optional packages with `pip install -r requirements-google.txt`.
3. Set `GOOGLE_OAUTH_CLIENT_ID` and `GOOGLE_OAUTH_CLIENT_SECRET` in your private local environment. Never commit these values or paste them into chat.
4. From a local Python session, run `google_integrations.connect_google("gmail")` and/or `google_integrations.connect_google("calendar")`. A browser consent window opens; Google tokens are stored using the operating system credential vault through keyring. If a secure vault is unavailable, JARVIS refuses to store tokens.
5. Use `list_gmail_messages()` and `list_calendar_events(start, end)` to read summaries. Use `send_gmail_message(..., user_approved=True)` or `create_calendar_event(..., user_approved=True)` only after reviewing and approving the exact recipient/content or event details.
6. Use `disconnect_google("gmail")` or `disconnect_google("calendar")` to revoke and remove saved credentials.

This is a local desktop integration. Google credentials and message/calendar data are not sent to the hosted JARVIS API. Real account authorization and end-to-end validation still require your Google OAuth client and consent.


### Desktop/voice Google commands

- `connect gmail` / `connect calendar` opens the local Google consent flow.
- `check email` reads recent message snippets; it does not fetch full message bodies.
- `upcoming calendar events` lists the next seven days in Asia/Colombo time.
- `send email to address@example.com subject Subject text body Message text` previews the exact email. It sends only after the next command is `confirm send email`.
- `create calendar event Title start 2026-12-28T10:00 end 2026-12-28T11:00` previews the event. It creates only after the next command is `confirm create calendar event`.
- `cancel` discards a pending action. Any unrelated next command also expires the pending approval.


- `send whatsapp to +94771234567 message Message text` previews the exact WhatsApp message. It sends only after the next command is `confirm send whatsapp`; `cancel` discards it. Configure `WHATSAPP_ACCESS_TOKEN` and `WHATSAPP_PHONE_NUMBER_ID` locally first.


## Safe action orchestration (V3.3 foundation)

The `orchestrator.py` module provides typed, allow-listed action plans and a local SQLite execution journal at `data/action_runs.sqlite3`. Sensitive arguments and results are redacted before logging. External or destructive actions require explicit approval. Retries are disabled unless an action is explicitly marked retry-safe. Timeouts use cooperative cancellation: registered executors must poll the supplied cancellation event before irreversible work. The module does not execute arbitrary model-generated shell commands. Desktop/Google/WhatsApp command wiring and a visual approval/history panel remain follow-up integration work.


## Screen intelligence and OCR (V3.4)

Screen capture is one-shot and requires an explicit second command. Say `analyze my screen`, review the prompt, then say `confirm screen analysis`; or say `read my screen` followed by `confirm screen OCR`. Any unrelated next command expires the approval, and `cancel` discards it. Captures are written to a unique temporary file and deleted after processing. Vision is restricted to a local Ollama endpoint; remote `OLLAMA_HOST` values are rejected. OCR runs locally with the optional `requirements-vision.txt` package plus the separately installed Tesseract engine. No persistent screen-capture permission is stored.


### Explicit memory-assisted answers

JARVIS does not automatically inject saved memories into ordinary AI requests. To use relevant saved facts/preferences for one answer, type or say `ask using memory: [your question]`. JARVIS retrieves matching records with their category and source, and forces local Ollama inference for that request; if local Ollama is unavailable, it does not fall back to a cloud provider. Ordinary questions continue to use the configured provider routing without saved-memory context.


Read-only Gmail and Calendar requests also pass through the application-owned action executor registry and local SQLite action journal. They use bounded result counts and explicit time windows, require no write approval, and are marked retry-safe. Approved Gmail sends, Calendar event creation, WhatsApp sends, screen-vision, and OCR operations use the same registry with the required confirmation gate. Sensitive arguments and results are redacted before journal storage. External APIs use bounded HTTP timeouts; the orchestration layer does not abandon an in-flight irreversible request at its own thread timeout boundary.


The dashboard's **Activity** section reads recent action records directly from the authenticated loopback companion. It never reads the hosted backend or exposes the journal to cloud services; sensitive values are redacted before the local SQLite write.


## Windows quick setup

Open PowerShell in the repository folder and run:

    Set-ExecutionPolicy -Scope Process Bypass
    .\setup_windows.ps1

Optional integrations can be installed during setup with -WithGoogle, -WithOCR, or -WithOfflineVoice. The installer creates the virtual environment, installs desktop and local-companion dependencies, creates the root .env from .env.example, and generates a private companion token. It prefers Python 3.13, 3.12, or 3.11. If only Python 3.14 is available, PyAudio may require installing Python 3.13 instead.

Start the local companion in one PowerShell window with .\run_companion.ps1, then start the desktop command center with .\run_jarvis.ps1. Copy JARVIS_COMPANION_TOKEN from local_companion/.env into the dashboard Assistant tab. Keep that token private. The companion binds to 127.0.0.1 only.

## Local secrets and integrations

The root .env file is loaded by the desktop entry point and excluded from Git. Add OPENAI_API_KEY there only if you want cloud AI; otherwise local Ollama can be used. Gmail/Calendar require your own Google OAuth Desktop client ID/secret and consent flow. Install the optional dependencies with `pip install -r requirements-google.txt`, create an OAuth client of type **Desktop app** in Google Cloud Console, enable Gmail API and Google Calendar API, then put the client ID and secret in your local root `.env`. Start JARVIS and run `connect gmail` and `connect calendar`; approve the requested scopes in the browser. Tokens are stored only in the operating-system credential vault. WhatsApp requires a Meta WhatsApp Cloud API access token and phone-number ID in the local `.env`. After configuring accounts, run `verify integrations` from JARVIS. This performs read-only authentication checks and does not send messages or create events. Only run the explicit send/create commands when you intend to approve their exact preview. OCR additionally requires the Tesseract engine installed on Windows. Never commit these credentials or paste them into chat.


For a single-window workflow, run start_all.ps1; it opens the local companion in a separate PowerShell window and then starts the desktop command center.
