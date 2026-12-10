# AGENTS.md — backend/app/transcription

The code map of `app/transcription/`. [backend/AGENTS.md](../../AGENTS.md) holds the backend's commands and rules, and this file never repeats them.

## Code map

- `app/transcription/`: the dictation of the chats: `service.py`, `MAX_AUDIO_BYTES`, `MAX_AUDIO_SECONDS`, `AudioUpload`, `read_audio()`, the checks of a recording, 400 `invalid_request` for an empty one, 413 `audio_too_large` for a larger or longer one and 415 `unsupported_audio`, by `detect_audio_format()`, WebM, Ogg or MP4 by its magic bytes, whatever the declared type, and by `audio_seconds()` of `duration.py`, the length counted from the audio packets, Opus in WebM and Ogg by each packet's first bytes and AAC in MP4 by the sample counts, never from a header's stated length, None for another codec, more than one track, laced blocks or a damaged file, and `transcribe_audio()`, one `post()` to OpenRouter's `audio/transcriptions` with the recording as base64 and no language, so that the text stays in the language spoken, which logs the text's length; `schemas.py`, `TranscriptionResponse`; `router.py`, `POST /api/transcribe`, the field `audio` of a multipart body, which records what the provider billed under the kind `transcription`, a billed failure's too. Nothing stores the recording or the text, and the upload's temporary file closes with the request, a failed one's too.
