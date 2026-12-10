# ADR-0037: The prompts and the reasoning efforts of the chat model are kept by model

**Status:** Accepted · 2026-11-22 · Updated 2026-12-10

## Context

- **One setting, four uses.** `CHAT_MODEL` runs the assistant, the Before you buy sessions, the judge of the search for replaceable things and the extraction of the functions. Each has a prompt and a reasoning effort, and each was a pair of constants beside its call.
- **The constants fit one model,** `openai/gpt-5.6-luna`. The judge's prompt was written against runs of the replaceable eval on it ([testing.md](../testing.md#replaceable-eval)), and the assistant's effort, `none`, is one that some models lack.
- **Another model is being tried.** Two judged runs of that eval with `openai/gpt-6.1-terra`, on the prompt written for Luna, matched all four planted pairs and let more things go, some wrongly, so its prompt needs work of its own. Editing the one prompt for it would lose what was measured on Luna, and a switch back would not bring it back.
- **The judge's version was one number for every model,** in the hash of each stored verdict. A change to the prompt for one model would have retired the verdicts that another model made.
- **The alternatives weighed:**
  - **A setting per prompt, or prompt files in the data directory:** a prompt goes with its output schema, its parser and the runs of its eval, which a person who runs an instance has no part in. The settings keep the model's ID alone.
  - **A tuning per model family,** matched by the start of the ID: a later model of a family is another model, and a prompt measured on one is a guess on the next.
  - **Text files, one per model:** some prompts are built from the code's constants, and a module keeps a prompt next to the schema that it describes.

## Decision

- **A tuning is a use of the chat model as tuned for one model:** its prompt and its reasoning effort, `Tuning` in `backend/app/llm/tuning.py`. Each use keeps its tunings beside the code that calls the model, in a mapping from an OpenRouter model ID to a tuning: `ASSISTANT_TUNINGS`, `BEFORE_YOU_BUY_TUNINGS`, `JUDGE_TUNINGS`, `EXTRACTION_TUNINGS` and `SUMMARY_TUNINGS`, that of the summary of the assistant's conversation ([ADR-0024](0024-assistant-conversation-on-the-server.md)).
- **The model's exact ID picks the tuning,** through `tuned_for()`. A model without a tuning of its own runs on the prompt of the default chat model, `DEFAULT_CHAT_MODEL` in `backend/app/config.py`, at its own default reasoning effort: the request sends none. An effort is a value that one model was measured at, and OpenRouter's model list shows that many models lack the default's. A model whose reasoning cannot be turned off, such as Claude, Gemini or Grok, refuses the assistant's `none`, and every request of the use would fail.
- **The keys are the IDs as text,** not the default's constant, so that a change of the default leaves each tuning under the model that it was measured on. A test holds that every mapping has a tuning for the default.
- **The judge's tuning carries a version,** `JudgeTuning.version`, which the hash of a stored verdict holds with the model and the effort. A change to a model's prompt raises that tuning's version and retires the verdicts made under it alone. A change to the schema or to what the input renders of an item, which every model reads, raises every tuning's.
- **A tuning holds the text that the app wrote for the model, and nothing else.** What the code adds to a prompt in a request, the notes about the person, the date, the thing and the items near it, the output schemas, the tools with their descriptions, the limits of the calls and the tokens and the deadlines are shared by the models. One of them joins the tuning when a model needs its own.
- **A model gets a tuning when the author measures it:** an entry in the mapping of a use, with a prompt in a constant of its own, which starts as the default's text and changes by that use's own checks, the judge's by runs of the replaceable eval on that model. A use without an entry for the model keeps running on the default's prompt. A model measured on the default's tuning as it is gets an entry with the default's text and effort: `openai/gpt-6.1-terra` has one in every use, its own in the judge's.
- **The replaceable eval judges under the tuning of the model it is given,** and its report names the model whose prompt was used when the judge had none of its own.
- **The recognition stays as it is,** with a model setting of its own and one prompt.

## Consequences

- **A change of `CHAT_MODEL` changes the prompts and the efforts with it,** for each use that has a tuning for the new model, at the next start of the server.
- **Work on one model's prompt leaves another's as it was,** with the runs that measured it, and retires no verdict that another model made.
- **A model without a tuning still runs on prompts that nothing measured on it,** at its own default effort, which may be higher than the default's, so a use may be slower and cost more on it ([settings.md](../settings.md)). The stored verdicts of such a judge are judged again once, because the effort is in their hash.
- **A rule that changes for every model is edited in every tuning's text:** a new tool of the assistant, or a new field of a schema. The tunings stay few, one per model that the author measures.
- **The stored verdicts stand:** the tuning of `openai/gpt-5.6-luna` has the version, the prompt and the effort that the judge had, so their hashes are the same.
- **No setting, no migration and no change to the API.**
