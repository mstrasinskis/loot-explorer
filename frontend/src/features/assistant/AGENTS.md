# AGENTS.md — frontend/src/features/assistant

The code map of `src/features/assistant/`. [frontend/AGENTS.md](../../../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Code map

- `AssistantChat.tsx`: the chat on `/`.
  - The conversation is the server's, from `GET /api/assistant/messages` through `useConversation()` in `assistantApi.ts`, so a reload shows it on every device. Nothing is sent before it has loaded, because the server puts it before each message.
  - A location whose state carries a name from *Ask about it* (`readAskAbout()`) starts the draft with it and a colon, once, focuses the field with `Composer`'s `focusRequest`, and replaces the entry without it (`withoutAskAbout()`), so a reload starts no message.
  - Each message goes alone through `sendMessage()`, under an ID that the chat makes. A retry sends the failed message again under the same ID, so an answer that the server stored meanwhile comes back without another run.
  - `appendExchange()` puts the answered exchange in the query's cache, trimmed to the 40 that the server keeps. The server folds older exchanges into its summary after an answer, so a reload may show fewer.
  - The send is a mutation under `SEND_MUTATION_KEY`. The `onSuccess` in its options, which appends the exchange and calls `invalidateItems()` after a successful `update_item`, runs wherever the person is. The chat reads the latest send through `useMutationState()`, so a chat opened again during or after a run shows its message, steps, progress and retry. The steps and the progress live in `assistantRun.ts`, a zustand store in memory, under the message's ID.
  - An answer's `openItemId` opens through the `onSuccess` of the `mutate()` call, which runs only while the chat that sent the message is open, so no answer takes the person from another page. With an item open, the new one replaces its history entry.
  - While `find_replaceable` compares, the stream's `progress` events replace the progress line. `sendMessage()` moves the request's deadline once, by the search's three minutes, when the first arrives ([ADR-0036](../../../../docs/adr/0036-decluttering-in-the-chat.md)).
  - `geolocation.ts` reads the location when an answer says `needsLocation`, rounded to two decimals. The chat keeps it in its own state only. The browser has no Geolocation API outside a secure context.
  - An answer's `purchase` offers *Think it over*, which starts a Before you buy session without a photo through `useStartSession()` in `src/features/beforeYouBuy/beforeYouBuyApi.ts`.
  - The `role="log"` region renders only once the conversation has loaded, so a screen reader reads out the turns that join it and not those it opened with.
  - The intro's buttons send ordinary messages through `sendTurn()`; the assistant answers them from the help.
  - The items that the capture review saved come from `location.state` through `readAddedItems()`, with what the capture cost. They show as an `added` turn after the exchanges that were there and before those sent since, with the cost under them only with `showAiCosts`. The chat then clears the state, so a reload forgets them, and never sends that turn to the assistant.
- `AssistantMessage.tsx`: one turn. Links to the cited items carry the answer's item IDs, so the item dialog pages through them. The footer credits Open-Meteo under an answer whose weather call succeeded, and shows the price only with `showAiCosts`.
- `WeatherLines.tsx`: the line of each window of the forecast that the answer read, up to three, above its reply: the weather's icon by its words, the weather with the hours it rains or snows, the temperatures and the strongest gust in m/s, with the day before each line of an answer about several. An answer stored before the field has none.
- `StepLine.tsx`: a tool call in words, from `describeStep()`, with a generic line for a tool it does not know.
- `ReplaceableGroups.tsx`: the groups of a search for replaceable things. The marks and the photos come from `useAllItems()`, so an earlier answer shows today's marks. A thing marked loved since is not offered to go, and a deleted one keeps its name.
