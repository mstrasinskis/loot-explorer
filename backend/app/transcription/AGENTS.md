# AGENTS.md — backend/app/transcription

The code map of `app/transcription/`. [backend/AGENTS.md](../../AGENTS.md) holds the backend's commands and rules, and this file never repeats them.

## Code map

- `app/transcription/`: the dictation of the chats, `POST /api/transcribe`, with the recording in the multipart field `audio`. Nothing stores the recording or the text.
  - `service.py`: `read_audio()` takes WebM, Ogg or MP4 by its magic bytes, whatever the declared type, within `MAX_AUDIO_BYTES` and `MAX_AUDIO_SECONDS`. `transcribe_audio()` sends no language, so the text stays in the language spoken.
  - `duration.py`: `audio_seconds()` counts the length from the audio packets, never from a header: a header can say anything, the provider bills every packet, and the size does not bound the length. A recording it cannot count is refused.
  - `router.py` records what the provider billed under `transcription`, a billed failure's too.
