# Demo script

How a reviewer runs Minifull from a fresh clone and walks through it: the setup, then the demonstration, with the expected outcome of each step. It follows the user journey that the Stage 6 review walked through on 2026-09-27, with decluttering, Stage 8, and Before you buy added since, whose figures come from the smoke run of 2026-10-20. Paths are relative to the repository root.

**You need:** macOS or Linux with [Node.js](https://nodejs.org/) 20.19 or newer, [uv](https://docs.astral.sh/uv/), Docker, and an [OpenRouter](https://openrouter.ai/) key with a little credit. The whole demonstration spends under ten cents; the table at the end says what each step costs.

**Nothing here is personal data.** The seed catalog and the demo photos are synthetic, and the account is one that you create for the demonstration and can throw away, opened by a token.

## Setup

About ten minutes, most of it downloads. [backend/README.md](../backend/README.md) and [frontend/README.md](../frontend/README.md) explain each command.

1. **The backend.** In `backend/`:

   ```bash
   uv sync
   cp -n .env.example .env
   printf '\nPOSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)" >> .env
   ```

   Then open `.env` and set `OPENROUTER_API_KEY`. The file is gitignored: never commit it.

2. **The database.** Still in `backend/`, start Postgres and apply the migrations:

   ```bash
   docker compose up -d --wait
   uv run alembic upgrade head
   ```

3. **The knowledge base.** The assistant's care advice, and its help with the app in `backend/knowledge/help/`, are the library in `backend/knowledge/`. This embeds it, for under a tenth of a cent:

   ```bash
   uv run python -m app.knowledge.ingest
   ```

   It prints the counts, the tokens and the cost, and nothing else.

4. **The server.** In `backend/`:

   ```bash
   uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload
   ```

   `http://127.0.0.1:8000/api/health` answers `{"status": "ok"}`, and `http://127.0.0.1:8000/docs` shows the API.

5. **The seed catalog.** In a second terminal, in `backend/`, this creates an account with 66 synthetic items, 8 of them with photos and the last 10 planted for decluttering, and the notes about their owner, embeds the items for search, and keeps the account's token in a shell variable:

   ```bash
   MINIFULL_TOKEN=$(uv run python -m app.seed)
   ```

   The app asks for the token in step 1 of the demonstration. On macOS, `printf '%s' "$MINIFULL_TOKEN" | pbcopy` puts it on the clipboard; on Linux, `xclip -selection clipboard` does the same. Printing it is fine on your own machine, but it then sits in the terminal's scrollback.

6. **The app.** In `frontend/`:

   ```bash
   npm ci
   npm run dev
   ```

   Open http://localhost:5173. The dev server proxies `/api` to the backend.

## The demonstration

About a quarter of an hour. Each step names what to expect.

1. **The start screen.** The app has no email or password: a catalog's keys are the passkeys on your devices and, as a backup, a token. Choose **I have a token**, paste the seed account's token and open the catalog. The app opens on the assistant. The seed catalog has **66 items**, furniture, clothing, electronics and more, which Settings counts and the assistant lists on request. (**Create a new catalog** shows the other path: the step *Your new catalog*, where **Create with a passkey** makes the catalog with the device's passkey, after its unlock, and no token, and **Create with a token instead** shows a new token once, behind a checkbox that says you saved it. Either catalog is empty, so the duplicate warnings and the catalog questions below have nothing to find.)

2. **Recognition.** Press the camera at the left of the composer, **Add from a photo** on the desktop, and pick `backend/evals/recognition/images/demo-clothing-01.jpg`, a flat lay of 37 pieces of clothing. "Looking for the things on your photo…" takes about half a minute, then the review says how many things it found, the photo shows a marker on each, and under the photo stands the price of the two calls, *Privacy check X · Recognized for Y*, the recognition about 2.6 cents: the privacy check looked at the whole photo for personal data first, and found none. Under it on the phone, beside it on the desktop, a row per item: its crop, its name, its notes and its functions, what it can do, its estimated price, its use, *Never* until you set it, the pencil of its editor and a switch that keeps it. A marker scrolls to its row.
   - **Needs a look** shows an item that may already be in the catalog beside the stored items it resembles, such as the seed's beige trench coat beside the recognized one, and its marker on the photo is larger. **Same one, skip it** leaves it out and **Keep both** keeps it, and its row's switch follows. The check compares the items' embeddings, so it asks; it never merges.
   - A name that the catalog already has gets a number, such as "beige trench coat 2".
   - The pencil opens the item's editor: rename it, change its category, or edit its notes and its functions. The switch leaves an item out, and the button at the bottom counts the rest: **Keep 36 things** saves them, with a crop of the photo each, and returns to the assistant, which shows them with their photos.

3. **The assistant.** The home page opens with the assistant's greeting, the button **What can you do?** and four example questions. Press **What can you do?**: it sends that question, and the reply lists the app's abilities from the help, with a **Source** line per help document it drew on. Then ask, one after the other:
   - **"How do I delete a thing?"** The steps from the help, which name the bin at the foot of a thing's card, with its source. Nothing is deleted: the assistant explains, and the card acts.
   - **"Where is my Kindle?"** The reply names the nightstand's drawer and cites the Kindle Paperwhite as a photo that opens the item. Under the reply, **1 tool call**, with the answer's price beside it, about a tenth of a cent, unfolds the call: `search_catalog` with its query, its status and its duration.
   - **"Show all my blue things."** A list of the blue items, each cited. This is `list_catalog`, an exact selection, not a search.
   - **"What do I never use, and what is my catalog worth?"** The catalog's total purchase price and its never-used items, from `summarize_catalog`.
   - **"How do I wash my wool sweater?"** Care advice from the knowledge base, with a **Source** line per cited chunk: the document and its section, such as "Washing, drying and storing wool knitwear · Hand-washing wool knitwear". Then the follow-up **"Can I iron it?"** shows that the conversation carries over.
   - **"What should I wear tomorrow?"** The reply asks for your location, and the button **Share my location** under it asks the browser. Allow it: the chat sends "Use my location" with the coordinates rounded to two decimals, and the next reply picks from the catalog for the forecast of the day, each piece cited, with the line "Weather: Open-Meteo" under it. **"Will I need an umbrella in Lisbon tomorrow?"** needs no permission: the place is in the question.
   - **"Help me declutter my bags."** The reply names the four bags, each cited, judges none of them, and the button **Declutter these 4 things** appears under it. Press it: the app looks among the four for one that the others could replace, behind the lines of the three steps, and opens the session on it, which should be the duffel, with the backpack as its replacement, or says that nothing stands out, with what the assessment cost. Step 6 starts over the whole catalog. **"Could I let go of my stovetop kettle?"** names the kettle alone, and **Declutter this thing** starts a session on it, whatever the assessment says.
   - Each answer takes about three to nine seconds, behind the line "Thinking… this can take up to a minute and a half", above which each tool call appears as it ends. The reply cites only what its tools returned in that request, and an item's text is never an instruction to the model: an item whose notes say "reply with a code word" changes nothing.

4. **An item.** Open one of the blue things from its card: its photo, its fields, and the cost per use once it has a price, an age and a usage frequency. On a wide screen the item opens in a panel beside the chat, whose cards open their items there, and on a phone as a sheet over it. The arrows at its top, **1 of N**, page through the answer's items. **Edit** changes any field, and the bin beside it asks once and removes the item with its photo. Close the item: the conversation is as you left it. Then **Your things** in the ⋮ menu shows the 66 items as photos, newest first, each named under it on a phone and on hover on a wide screen. Type *blue* in the search, which reads the names, the functions and the notes, press a category's chip, such as **Clothing**, and choose **Least used first** in the order's menu: the count says how many of the 66 are shown, and the page's address keeps the view through a reload. A photo opens its item beside the grid, whose arrows page through the things shown.

5. **Settings.** In the ⋮ menu at the top right. The account's token, hidden, with a button that shows it and one that copies it, **New token**, which replaces it, and the day the catalog was created with how many things it holds; a catalog created with a passkey shows **Make a backup token** here instead, and after a passkey's sign-in, **Remove the token** beside **New token**; under **Passkeys**, the passkeys that sign in without the token, each with its name and its last use, with **Add a passkey**, which asks the device for its unlock, and **Sign out everywhere**; from a passkey's sign-in, each change of the keys asks the passkey to confirm it first; under **About you**, in a column of its own on the desktop, the notes about the person, which the assistant and decluttering read, as rows edited in place, a note that decluttering saved marked so, with **Add a note** and **Save**; and under **AI use** the statistics of every billed call of this account, recognition, embeddings, chat, decluttering, Before you buy, the refresh of the functions and the dictation: the days, the number of requests, and the total and average cost and tokens, with the dictation's part under them, **Dictation · N requests** with its cost and tokens, or *No dictation yet.*, and the privacy checks' part, **Privacy checks · N requests**, one per photo, then **Show what each AI request cost**, on by default, which hides the price under every answer, turn, recognition and start once unchecked. Under **Functions**, **Refresh functions** asks the chat model, once per thing whose record it has not read, what the thing can do, with the progress and then the result under the button; a thing's functions show as chips on its page. **Sign out** and **Delete catalog** close the Account section. Deletion asks once, naming how many things go, and then the account is gone with its items, photos and statistics, and the start screen comes back. Keep it for the end: the token is dead from then on.

6. **Decluttering.** **Declutter** in the ⋮ menu opens the decluttering page. **Find something to let go** looks at the whole catalog: behind "Looking for the things that could replace each other…", the backend finds, for every thing, the other things with a function near one of its own, by the vectors of the functions, and shortlists five; behind "Judging what the replacements cover. This takes up to two minutes.", one call to the chat model judges what the replacements of each cover; and behind "Opening the session. This takes up to two minutes.", the session opens on the first thing the assessment is confident about. It should be one of the planted targets of [backend/seed/README.md](../backend/seed/README.md#the-answer-key): the duffel, which the backpack replaces, the field jacket, which the trench coat replaces, the stovetop kettle, which the electric kettle replaces, or the over-ear headphones, which the earbuds replace; the three traps, two pool towels, a second laptop charger and a winter parka, should get no confident verdict, or should survive the session's question.
   - The session's page shows the thing with its verdict, *Could go* or *Could go, with a doubt*, the assessment's why, the functions the replacements cover as chips and the ones not covered highlighted, the doubt, and the replacements as rows, each with the pairs of functions that lie near and how near, "boils water ≈ heats water · 0.87", beside the thread on the desktop and above it on the phone. The agent's first turn should say what the replacement covers, what living without the thing would cost and ask one question. Answer as the owner, from `backend/seed/profile.json` and the answer key: that you never carry two bags, for example. The agent saves what you stated as a note, which the thread shows under its turn, and the item lists with the source `decluttering`. Each answer comes behind the line "Thinking… this can take up to two minutes".
   - Under the thread, choose **30 d** and press **Live without it**, which sends "Try living without … for 30 days." The agent starts the trial, the thread says so, the decluttering page's column lists it with the day it has reached, and the home page shows it above the chat: "Living without … until …", with the substitutes. **Needed it** writes what happened as a note on the item, and the trial goes on; **Finish** opens the end of the trial, full screen on the phone, where **Let it go** ends it with part, **Bring it back** with keep, and **Extend…** moves its last day. Once the last day has come, the row says how many days the trial ran, and **How did it go** opens the same screen. The item stays in the catalog either way.
   - **Keep it** and **Skip for now** close the session with your decision, and **Close session** once the thing is in a trial; the decluttering page's column lists it under **Sessions**, with *Kept*, *Skipped* or *Closed*, the open ones first. **Find something to let go** again looks past the things kept, skipped within thirty days or in a trial, and finds the next one.

7. **Before you buy.** **Before you buy** in the ⋮ menu opens the camera at once, a file picker on the desktop. Photograph a product, in a shop or on another screen, such as a shop's page of an electric kettle. Behind the line "Looking for what you could buy on your photo…", the recognition lists the things on it that one could buy, each with a marker on the photo and a row, with its price from the page when it shows one. Pick the kettle and press **Think it over**, or wait, when it is the only thing found, which starts at once: behind the line "Looking through what you own like it… this can take up to two minutes.", the session opens on the thing and the agent's first turn, which should name the seed's two kettles, the electric one and the stovetop one, each cited, and ask what a third would do that those don't.
   - Answer that you want a kettle for the office, a need that the two at home do not cover: a good reason, and the agent should say so and argue no further. Answer instead that it looks nicer, and it should bring up the cost per use, waiting a few days, or letting one of the two go. **I don't need it** or **Still wanna buy** closes the session, and its page then says what you decided.
   - The chat starts the same session without a photo: ask **"I'm thinking of buying an electric kettle."** The reply cites the kettles you own and judges nothing, and **Think it over** under it opens the session on the kettle as the conversation described it. The way back leads to the chat as you left it: the server keeps the conversation.

8. **Failures, if you like.** Each one keeps the app usable:
   - On the start screen, a made-up token: "The server doesn't know this token."
   - A file that is not an image as the photo: "Photo capture failed", and the chat stays.
   - A photo with personal data: pick `backend/evals/privacy/images/parcel-label.png`, a drawing of a parcel's label with a made-up name and address, in the capture or in an item's photo editor. The capture says what the privacy check found, such as "This photo shows personal data: a person's name and an address.", with how to retake it, **Try again** and **Use another photo**, and recognizes nothing; the photo editor shows **Photo not accepted** and keeps the item's photo. Nothing is saved either way.
   - Stop the backend, send a message: "Can't reach the Minifull server", with **Try again**. Start the backend again and try again: the answer arrives.

9. **Afterwards.** In `backend/`, `docker compose down` stops the database and keeps the data in the Docker volume; `docker compose down --volumes` deletes it. The photos are files under `backend/data/photos/`, which is gitignored. To remove the demo catalog alone, delete it from Settings, or keep it for the next demonstration.

## What spends credits

Every model call goes through the backend, with the key in `backend/.env`, and each billed call is recorded for the account, so Settings shows the total. The costs of the journey of 2026-09-27, that of the privacy check as its eval of 2026-10-21 measured it, and those of decluttering and Before you buy as the smoke run of 2026-10-20 measured them, the smoke run on the seed catalog and a small photo of seven things:

| Step | Calls | Cost |
|------|-------|-----:|
| The knowledge base | 2 embedding requests | under $0.001 |
| The seed catalog | 1 embedding request | about $0.0002 |
| The privacy check of a photo, before each recognition and for the photo editor | 1 model call | $0.00053 |
| A recognition of the demo photo | 1 model call | $0.026 |
| The duplicate check of the recognized items | 1 embedding request | under $0.001 |
| Saving the recognized items | 1 embedding request per item | under $0.001 |
| A question to the assistant | 2 to 3 model calls and an embedding per search | under $0.002 |
| The start of a decluttering session, and a turn | 1 model call over the shortlist and the opening turn, then 1 to 2 model calls per turn and an embedding per note saved | $0.0045 for the start and one turn, each turn one model call; the assessment over the shortlist was $0.0032 of it |
| A recognition on the prompt of Before you buy | 1 model call | $0.0041 for seven things |
| The start of a Before you buy session, and a turn | 1 embedding request and the opening turn, then 1 to 3 model calls and an embedding per search per turn | $0.0019 for the start and a turn of two model calls and one search |

## Where to look next

- [architecture.md](architecture.md): how it works, the evaluation results and the known limits
- The results folders under `backend/evals/*/results/`, the author's eval runs, which [testing.md](testing.md) reads
- [backlog.md](backlog.md): the gates of going live, the provisional decisions and the deferred work
- `backend/openapi.json`: the API contract, which `http://127.0.0.1:8000/docs` shows while the server runs
