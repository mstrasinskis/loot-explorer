# AGENTS.md — frontend/src/features/dictation

The code map of `src/features/dictation/`. [frontend/AGENTS.md](../../../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Code map

- `useDictation.ts`: `useDictation()` records the microphone for up to a minute and sends the recording once to `POST /api/transcribe` through `transcriptionApi.ts`. The text joins the composer's draft as it is then, through `appendDictated()`. Each start and each cancel begins a new run, so a late answer of an older run changes nothing, and every way out stops the microphone's tracks.
- `DictationControls.tsx`: the button and the status line above the composer, which `Composer` renders in both chats.
