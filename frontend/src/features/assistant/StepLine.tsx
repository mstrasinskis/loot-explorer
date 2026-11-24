import type React from 'react';
import type { ToolCall } from './assistantApi';

/** A string argument of the call, in quotes, after a space, or nothing when the model gave none. */
const quoted = (call: ToolCall, name: string, before: string): string => {
  const value = call.arguments[name];
  return typeof value === 'string' && value.trim() !== '' ? ` ${before} “${value.trim()}”` : '';
};

type Step = {
  /** What the call did, with what it found. */
  done: (call: ToolCall) => string;
  /** What the call could not do. */
  failed: string;
};

// The steps by the tools' names. Each reads the summary that the server writes for its tool.
const STEPS: Record<string, Step> = {
  search_catalog: {
    done: (call) => `Searched your things${quoted(call, 'query', 'for')}: ${call.summary}`,
    failed: 'Could not search your things',
  },
  list_catalog: {
    done: (call) => `Listed your things: ${call.summary}`,
    failed: 'Could not list your things',
  },
  search_knowledge_base: {
    done: (call) => `Read the advice${quoted(call, 'question', 'on')}`,
    failed: 'Could not read the advice',
  },
  search_help: {
    done: (call) => `Read the help${quoted(call, 'question', 'on')}`,
    failed: 'Could not read the help',
  },
  summarize_catalog: {
    done: (call) => `Summed up your things: ${call.summary}`,
    failed: 'Could not sum up your things',
  },
  get_weather: {
    done: (call) => `Checked the weather in ${call.summary}`,
    failed: 'Could not check the weather',
  },
  find_replaceable: {
    done: (call) => `Looked for things that could replace each other: ${call.summary}`,
    failed: 'Could not look for things that could replace each other',
  },
  update_item: {
    done: (call) =>
      call.summary === 'nothing changed' ? 'Changed nothing' : `Changed ${call.summary}`,
    failed: 'Could not change the thing',
  },
};

/** A step of the run in progress, in words: what a tool call did, as the person reads it. */
export const describeStep = (call: ToolCall): string => {
  const step = STEPS[call.name];
  if (step === undefined) return call.status === 'ok' ? 'Did a step' : 'A step failed';
  return call.status === 'ok' ? step.done(call) : step.failed;
};

/**
 * One step of the run in progress. The answer's list of tool calls, under *Tool calls*, keeps the
 * calls as they were made.
 */
const StepLine: React.FC<{ call: ToolCall }> = ({ call }) => (
  <li className="wrap-anywhere">{describeStep(call)}</li>
);

export default StepLine;
