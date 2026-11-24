import { create } from 'zustand';
import type { SearchProgress, ToolCall } from './assistantApi';
import type { ToolCallRow } from './AssistantMessage';

/** The mutation key of a message sent to the assistant, by which the chat finds its run again. */
export const SEND_MUTATION_KEY = ['assistant', 'send'] as const;

type AssistantRun = {
  /** The ID of the message whose run this is. */
  messageId: string | null;
  /** The run's tool calls, each once it has ended. */
  steps: ToolCallRow[];
  /** Where the run's search for replaceable things stands, while it compares pairs of things. */
  progress: SearchProgress | null;
};

/**
 * The run in progress, outside the chat, so that a chat opened again while the run goes on, after
 * the person went to another page, shows its steps. In memory only.
 */
export const useAssistantRun = create<AssistantRun>(() => ({
  messageId: null,
  steps: [],
  progress: null,
}));

// The search for replaceable things, whose progress ends with its call
const SEARCH_TOOL = 'find_replaceable';

export const startRun = (messageId: string): void =>
  useAssistantRun.setState({ messageId, steps: [], progress: null });

/** Add a tool call that ended to the run of `messageId`, and to no other. */
export const addStep = (messageId: string, call: ToolCall): void =>
  useAssistantRun.setState((run) =>
    run.messageId === messageId
      ? {
          steps: [...run.steps, { ...call, id: run.steps.length }],
          // The search has ended, and the run thinks about its result.
          progress: call.name === SEARCH_TOOL ? null : run.progress,
        }
      : run,
  );

export const setProgress = (messageId: string, progress: SearchProgress): void =>
  useAssistantRun.setState((run) => (run.messageId === messageId ? { progress } : run));
