# ADR-0024: The server keeps the assistant's conversation, its last ten exchanges

**Status:** Accepted · 2026-10-19

## Context

- The assistant kept nothing between requests: the chat held the conversation in its page's state and sent its last 20 messages, text only, with each message ([ADR-0005](0005-langchain-for-search-and-the-assistant.md)). A reload, the capture screen, Settings and the way back from a Before you buy session started an empty chat, and a second device saw none of it, which the backlog carried as the conversation across pages.
- The decluttering and Before you buy sessions store their exchanges as JSON on the session's row and replay the last ten to their agents ([ADR-0017](0017-decluttering-with-write-tools.md), [ADR-0021](0021-before-you-buy.md)).
- The alternatives weighed: a LangGraph thread with the Postgres checkpointer, which ADR-0005 allows, and which brings a psycopg pool beside asyncpg, tables outside Alembic and outside the row-level security of ours, no foreign key to the account, and every message of every run, tool calls and results included, where the chat needs the exchanges as it showed them; the browser's storage, which keeps the conversation on one device and loses it with the token; a summary of the older turns, which pays a model call per turn; and tools over a profile of the person, facts saved on request, which the notes about the person in Settings already hold.
- The author chose the server minimum: a table of the exchanges, the last 20 messages kept, and no profile tools.

## Decision

- **One table, `assistant_messages`,** one row per exchange: the person's message and the answer as the API returned it, as JSON, under the ID that the chat makes for the message, with the account in the primary key, and a foreign key to the account that takes the rows with it. Row-level security is enabled, as on every table ([ADR-0013](0013-render-and-supabase.md)).
- **The server keeps the last ten exchanges,** 20 messages, the cap a request had: storing an exchange deletes the account's older ones, so the server never holds a long conversation, and nothing summarizes one.
- **A request is one message.** `POST /api/assistant/messages` takes the message with its ID, the date of today and the location once shared, puts the stored exchanges before it as the agent's history, text only, each answer as the chat showed it, the reply with its clarifying question under it, and stores the exchange once the run has answered, before the answer goes out. A failed run stores nothing. An answer that cannot be stored still goes out, with the error's type on the log line, as a usage record that cannot be written does; what Postgres cannot store in the answer's JSON, a NUL character or a lone surrogate in the model's text, is replaced by U+FFFD in the stored copy.
- **A message sent again under its ID gets its stored answer** and starts no run. The chat retries a failed request under the same ID, so an answer that was lost on its way, after the server stored it, comes back without another run and another bill. The same ID in another account is a message of its own.
- **`GET /api/assistant/messages`** returns the conversation, the last ten exchanges, oldest first, which the chat shows after a reload and on every device, and **`DELETE`** clears it: *Clear chat* in the header's menu, after a confirmation.
- **The location is not stored,** as [ADR-0018](0018-open-meteo-weather.md) decided: the chat keeps it until the page loads again. The items that the capture review saved stay a turn of the chat's own, which the server never sees.
- **No profile tools, no summary, no checkpointer.** The facts about the person stay the notes about them, which the person edits in Settings and decluttering saves ([ADR-0017](0017-decluttering-with-write-tools.md)); a summary of the older turns and a LangGraph thread are not adopted.

## Consequences

- **The same chat on every device,** and after a reload, the capture screen, Settings and a Before you buy session. The backlog's entry on the conversation across pages is done, and its entry on a summary of a long conversation starts from the stored exchanges.
- **The stored personal data grows by the conversation:** the person's messages and the answers, with the names of the items they cite, which the privacy decision must name among what is stored ([backlog.md](../backlog.md#privacy-and-legal-terms-d3)). The account's deletion takes them, and *Clear chat* deletes them on purpose.
- **A conversation forgets its start after ten exchanges,** as the chat did after 20 messages: a long talk loses its first turns, and nothing tells the person so.
- **The chat waits for the conversation to load** before it sends, so that a message follows what the server holds, and a failed load shows its error with a retry.
- **A deployment migrates:** the table comes with an Alembic migration, which the dev database and the cloud's pre-deploy command apply.
- **The API contract changed:** a request is one message under its ID, and a client that sends a list of messages gets 400.
