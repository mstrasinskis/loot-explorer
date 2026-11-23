# ADR-0038: A person chooses a quick or a thorough model for their chats

**Status:** Accepted · 2026-11-22 · Updated 2026-11-23

## Context

- **One chat model for everything.** `CHAT_MODEL` runs the assistant, the Before you buy sessions, the judge of the search for replaceable things and the extraction of the functions, for every account of the instance, with a prompt and a reasoning effort per model ([ADR-0037](0037-tunings-by-model.md)).
- **Two models with different strengths.** The trials of 2026-11-22 put `openai/gpt-6.1-terra` beside the default, `openai/gpt-5.6-luna` ([backlog.md](../backlog.md#provisional-chat-model-d6)). In the assistant Terra called the same tools for each question, asked the knowledge base how to dress in each of its answers on what to wear where Luna did in a few, wrote steps on lines of their own, and in Before you buy stopped arguing at a good reason that Luna kept arguing against. It took longer, about 3 to 7 seconds an answer against 3 to 4, and cost about five times as much, some $0.0035 an answer against $0.0007. Nothing measured which answers people find better.
- **Terra asks where Luna guesses.** Asked to set the price of "the kettle" in a catalog with two kettles, Terra asked which one in each of its runs, and Luna changed one of the two in each of its own, which a check in the code of `update_item` now refuses; under the prompt's check before a change, Luna still changed a thing that only a note tied to the person's words in one run of twelve, where Terra asked in each ([architecture.md](../architecture.md#known-limits-and-possible-improvements)). A wrong change to a person's things costs more than a slower answer.
- **The choice of speed and price is the person's.** Whoever runs an instance pays for it and picks its models, but how long a person waits and how much an answer may cost are theirs to weigh, and differ from one person to the next.
- **[ADR-0003](0003-single-recognition-model.md) keeps model selection out of the app,** for recognition: users cannot judge which model is better, and every model offered needs testing. A list of model IDs would ask the person exactly that.
- **The judge keeps its verdicts by the model.** The hash of a stored verdict holds the model, so that a change of the judge's model judges every pair again, at that model's price.
- **The alternatives weighed:**
  - **A setting of the device,** in the browser as the theme is: the backend picks the model, and the same person on their phone and their laptop would get two.
  - **A free choice of a model ID,** or a list of models: the person cannot weigh IDs, and each model offered is one more to test.
  - **The mode for every use of the chat model:** the judge would judge the catalog again at each switch, and the extraction of the functions did as well on both models, at five times the price on Terra.

## Decision

- **Two modes, named by what they do:** *Quick* and *Thorough*, the default of a new account, so that a person gets the answers that guess less until they choose sooner and cheaper ones. Settings offers them under *AI use* as one control, with a line on what each gives: quick answers come sooner and cost less, thorough ones are fuller, take longer and cost more. No model ID shows in the app.
- **Whoever runs the instance picks the two models:** *Quick* runs on `CHAT_MODEL`, and *Thorough* on `THOROUGH_CHAT_MODEL`, by default `openai/gpt-6.1-terra`. The same ID in both settings offers no choice, and the control does not show.
- **The mode belongs to the account,** in `accounts.chat_mode`, open beside the name: it is a preference, not content. `GET /api/accounts/me` gives it as `chatMode`, null when the instance offers no choice, and `PUT /api/accounts/me/chat-mode` sets it, without the password, because nothing in it outlives a sign-in. A mode chosen while the instance offers none is kept, and applies once it does.
- **The mode picks the model of the assistant and of the Before you buy sessions,** at each request, under the tunings of that model. The lifespan builds each use's model for each of the two IDs, and the dependency of a route takes the one of the account's mode. A switch applies from the next message, in a conversation or a session already under way too.
- **The judge of the search for replaceable things and the extraction of the functions stay on `CHAT_MODEL`,** whatever the mode: a search from the thorough assistant judges with the quick model. Whoever runs the instance gives them Terra by making it `CHAT_MODEL`.
- **The usage names the model that answered,** as each record did already, so that the statistics and each answer's cost say what a mode spent.

## Consequences

- **A person trades speed and price for fuller answers themself,** on every device of their catalog, and the cost line under each answer, when Settings shows it, says what the trade costs.
- **A new instance offers the choice,** with Terra as the thorough model, and whoever runs it removes the choice by setting `THOROUGH_CHAT_MODEL` to the ID of `CHAT_MODEL`.
- **A new account's chats cost the instance about five times as much** as on `CHAT_MODEL`, until the person chooses *Quick*. Whoever runs the instance who wants the quick model for everyone sets `THOROUGH_CHAT_MODEL` to the ID of `CHAT_MODEL`.
- **Two models are in use at once** for the two chats, each with the tunings that its ID picks. A thorough model without a tuning of its own runs on the default's, as any chat model does ([ADR-0037](0037-tunings-by-model.md)), and the smoke checks run on the quick one alone: their setup puts the seed account in the quick mode.
- **Two schema migrations:** the first adds the column with `quick` for every account, and the second makes `thorough` the default of a new one. An account made before keeps its mode, and no data moves.
- **The modes are two,** not a scale: a third would be one more model to try and one more line for the person to weigh.
