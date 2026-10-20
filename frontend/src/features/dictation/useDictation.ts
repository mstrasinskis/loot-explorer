import { useCallback, useEffect, useRef, useState } from 'react';
import { transcribe } from './transcriptionApi';

/**
 * The longest recording, which the backend refuses past by a few seconds. At the limit the
 * recording stops and goes to transcription.
 */
export const MAX_RECORDING_SECONDS = 60;
// A shorter recording is a slip of the finger, not worth a billed call.
const MIN_RECORDING_MS = 1_000;
// The formats that the backend reads, by preference: Chrome, Edge and Firefox record WebM, older
// Firefox Ogg, and Safari MP4.
const MIME_TYPES = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'];
// Plenty for speech, and a minute stays under 500 KB.
const AUDIO_BITS_PER_SECOND = 64_000;

const UNSUPPORTED_MESSAGE = "This browser can't record audio here. Type your message instead.";
const BLOCKED_MESSAGE =
  "Microphone access is blocked. Allow it in your browser's site settings to dictate.";
const NO_MICROPHONE_MESSAGE = 'No microphone was found. Connect one and try again.';
const MICROPHONE_FAILED_MESSAGE =
  "The microphone couldn't start. Close other apps that use it and try again.";
const RECORDING_FAILED_MESSAGE = 'The recording stopped unexpectedly. Try again.';
const TOO_SHORT_MESSAGE = 'The recording was too short. Speak a little longer and try again.';
const NO_SPEECH_MESSAGE = 'No speech was recognized. Try again closer to the microphone.';

type DictationPhase = 'idle' | 'starting' | 'recording' | 'transcribing';

export type Dictation = {
  phase: DictationPhase;
  /** The seconds recorded so far, while recording. */
  seconds: number;
  /** Why the last dictation failed, until the next one or a keystroke. */
  error: string | null;
  start: () => Promise<void>;
  /** Stops the recording and sends it to transcription. */
  stop: () => void;
  /** Drops the recording, or the transcription on its way. */
  cancel: () => void;
  dismissError: () => void;
};

const microphoneMessage = (error: unknown): string => {
  const name = error instanceof DOMException ? error.name : '';
  if (name === 'NotAllowedError' || name === 'SecurityError') return BLOCKED_MESSAGE;
  if (name === 'NotFoundError' || name === 'OverconstrainedError') return NO_MICROPHONE_MESSAGE;
  return MICROPHONE_FAILED_MESSAGE;
};

// Stopping the tracks turns the browser's microphone indicator off.
const release = (stream: MediaStream) => {
  for (const track of stream.getTracks()) track.stop();
};

/** The draft with the dictated text after it, cut to the composer's limit, as a paste is. */
export const appendDictated = (draft: string, text: string, maxLength: number): string => {
  const separator = draft === '' || /\s$/.test(draft) ? '' : ' ';
  return `${draft}${separator}${text}`.slice(0, maxLength);
};

/**
 * Dictation: records the microphone until `stop()`, or for MAX_RECORDING_SECONDS, sends the
 * recording to transcription once, and hands its text to `onText`. Cancelling, and unmounting,
 * release the microphone and drop the recording, or the transcription on its way, whose answer
 * then changes nothing.
 */
export const useDictation = (onText: (text: string) => void): Dictation => {
  const [phase, setPhase] = useState<DictationPhase>('idle');
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);
  // Each start and each cancel begins a new run, and the callbacks of an older run change nothing.
  const runRef = useRef(0);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const startedAtRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const onTextRef = useRef(onText);

  useEffect(() => {
    onTextRef.current = onText;
  });

  const cancel = useCallback(() => {
    runRef.current += 1;
    const recorder = recorderRef.current;
    recorderRef.current = null;
    if (recorder !== null) {
      if (recorder.state !== 'inactive') recorder.stop();
      release(recorder.stream);
    }
    abortRef.current?.abort();
    abortRef.current = null;
    setPhase('idle');
  }, []);

  useEffect(() => cancel, [cancel]);

  const transcribeRecording = useCallback(async (run: number, recording: Blob) => {
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const text = await transcribe(recording, controller.signal);
      if (run !== runRef.current) return;
      if (text === '') setError(NO_SPEECH_MESSAGE);
      else onTextRef.current(text);
    } catch (failure) {
      if (run !== runRef.current) return;
      setError(failure instanceof Error ? failure.message : RECORDING_FAILED_MESSAGE);
    } finally {
      if (run === runRef.current) {
        abortRef.current = null;
        setPhase('idle');
      }
    }
  }, []);

  const stop = useCallback(() => {
    const recorder = recorderRef.current;
    if (recorder === null || recorder.state === 'inactive') return;
    setPhase('transcribing');
    recorder.stop();
  }, []);

  const start = useCallback(async () => {
    if (recorderRef.current !== null || abortRef.current !== null) return;
    setError(null);
    if (
      navigator.mediaDevices?.getUserMedia === undefined ||
      typeof MediaRecorder === 'undefined'
    ) {
      // No API at all, as on a page served over plain HTTP from another host than localhost
      setError(UNSUPPORTED_MESSAGE);
      return;
    }
    runRef.current += 1;
    const run = runRef.current;
    setPhase('starting');
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (failure) {
      if (run !== runRef.current) return;
      setPhase('idle');
      setError(microphoneMessage(failure));
      return;
    }
    // Cancelled, or the chat closed, while the browser asked for the microphone
    if (run !== runRef.current) {
      release(stream);
      return;
    }
    try {
      const mimeType = MIME_TYPES.find((type) => MediaRecorder.isTypeSupported(type));
      const recorder = new MediaRecorder(stream, {
        mimeType,
        audioBitsPerSecond: AUDIO_BITS_PER_SECOND,
      });
      const chunks: Blob[] = [];
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunks.push(event.data);
      };
      recorder.onerror = () => {
        if (run !== runRef.current) return;
        // The stop that follows an error then drops what was recorded.
        runRef.current += 1;
        recorderRef.current = null;
        release(stream);
        setPhase('idle');
        setError(RECORDING_FAILED_MESSAGE);
      };
      // Also when the microphone goes away, such as a headset unplugged
      recorder.onstop = () => {
        release(stream);
        if (run !== runRef.current) return;
        recorderRef.current = null;
        const recording = new Blob(chunks, { type: recorder.mimeType });
        if (Date.now() - startedAtRef.current < MIN_RECORDING_MS || recording.size === 0) {
          setPhase('idle');
          setError(recording.size === 0 ? RECORDING_FAILED_MESSAGE : TOO_SHORT_MESSAGE);
          return;
        }
        setPhase('transcribing');
        void transcribeRecording(run, recording);
      };
      recorder.start();
      startedAtRef.current = Date.now();
      recorderRef.current = recorder;
    } catch {
      release(stream);
      setPhase('idle');
      setError(UNSUPPORTED_MESSAGE);
      return;
    }
    setSeconds(0);
    setPhase('recording');
  }, [transcribeRecording]);

  useEffect(() => {
    if (phase !== 'recording') return;
    const timer = setInterval(() => {
      const elapsed = Date.now() - startedAtRef.current;
      setSeconds(Math.min(Math.floor(elapsed / 1000), MAX_RECORDING_SECONDS));
      if (elapsed >= MAX_RECORDING_SECONDS * 1000) stop();
    }, 250);
    return () => clearInterval(timer);
  }, [phase, stop]);

  const dismissError = useCallback(() => setError(null), []);

  return { phase, seconds, error, start, stop, cancel, dismissError };
};
