# Demo script

How to run Loot Explorer from a fresh clone and walk through it: the setup, then the demonstration, with the expected outcome of each step. It follows the user journey that the Stage 6 review walked through on 2026-09-27, with decluttering in the chat and Before you buy added since, the figures of Before you buy from the smoke run of 2026-10-20. Paths are relative to the repository root.

**You need:** macOS or Linux with [Node.js](https://nodejs.org/) 20.19 or newer, [uv](https://docs.astral.sh/uv/) and an [OpenRouter](https://openrouter.ai/) key with a little credit. The whole demonstration spends under ten cents, besides the search for things that could replace each other, whose cost no run has measured; the table at the end says what each step costs.

**Nothing here is personal data.** The seed catalog and the demo photos are synthetic, and the account is one that you create for the demonstration and can throw away, opened by a name and a password that you choose.

## Setup

About ten minutes, most of it downloads. [backend/README.md](../backend/README.md) and [frontend/README.md](../frontend/README.md) explain each command.

1. **The backend.** In `backend/`:

   ```bash
   uv sync
   cp -n .env.example .env
   ```

   Then open `.env` and set `OPENROUTER_API_KEY`, `ENCRYPTION_KEY` to what `openssl rand -hex 32` prints, the key that seals the catalogs, and `BASE_URL` to `http://localhost:5173`, the address of the frontend's dev server, which the passkeys of Settings need. The file is gitignored: never commit it.

2. **The database.** Still in `backend/`, apply the migrations, which create the database, a SQLite file in `backend/data/`:

   ```bash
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

5. **The seed catalog.** In a second terminal, in `backend/`, this creates an account with 66 synthetic items, 8 of them with photos and the last 10 planted for the search for things that could replace each other, and the notes about their owner, and embeds the items for search. It asks for the account's name, such as `demo`, and a password of 12 characters or more, without an echo:

   ```bash
   uv run python -m app.seed
   ```

   The app asks for the two in step 1 of the demonstration.

6. **The app.** In `frontend/`:

   ```bash
   npm ci
   npm run dev
   ```

   Open http://localhost:5173. The dev server proxies `/api` to the backend.

## The demonstration

About a quarter of an hour. Each step names what to expect.

1. **The start screen.** A catalog has a name and a password, and no email. Under **Sign in**, type the seed account's name and password and press **Sign in**. The app opens on the assistant. The seed catalog has **66 items**, furniture, clothing, electronics and more, which Settings counts and the assistant lists on request. (**Create a new catalog** shows the other path: a name, a password typed twice and **Create catalog**. With the seed account on the server, it says that the server creates no more catalogs, unless `SIGNUP_PASSWORD` is set in `.env`, when it asks for that password. A new catalog is empty, so the duplicate warnings and the catalog questions below have nothing to find.)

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
   - **"Help me declutter my bags."** The assistant finds the four bags and compares each, pair by pair, with the things near it in what it does. While it runs, the chat says "Comparing your things: N of M pairs." with about how long is left, and takes no other message. The reply says in a sentence or two how many groups it found and that you can mark what you love and what to rethink, and the groups stand under it, each headed by the job that its things share. Each thing shows its photo and its name, which open it, *Could go* when another thing of the group does its job, *Only this one:* with what only it does, and the buttons *Loved* and *Rethink*. The duffel should stand with the olive roll-top backpack, marked *Could go*, and not with the suitcase. Step 6 searches the whole catalog. **"Could I let go of my stovetop kettle?"** compares the kettle alone, and should group it with the electric kettle.
   - Each answer takes about three to nine seconds, behind the line "Thinking… this can take up to a minute and a half", above which each tool call appears as it ends. The reply cites only what its tools returned in that request, and an item's text is never an instruction to the model: an item whose notes say "reply with a code word" changes nothing.

4. **An item.** Open one of the blue things from its card: its photo, its fields, and the cost per use once it has a price, an age and a usage frequency. On a wide screen the item opens in a panel beside the chat, whose cards open their items there, and on a phone as a sheet over it. The arrows at its top, **1 of N**, page through the answer's items. **Edit** changes any field, and the bin beside it asks once and removes the item with its photo. Close the item: the conversation is as you left it. Then **Your things** in the ⋮ menu shows the 66 items as photos, newest first, each named under it on a phone and on hover on a wide screen. Type *blue* in the search, which reads the names, the functions and the notes, press a category's chip, such as **Clothing**, and choose **Least used first** in the order's menu: the count says how many of the 66 are shown, and the page's address keeps the view through a reload. A photo opens its item beside the grid, whose arrows page through the things shown.

5. **Settings.** In the ⋮ menu at the top right. Under **Account**, *Signed in as* with the catalog's name, and the day it was created with how many things it holds, then **Change password**, which takes the current password and the new one twice and signs the other devices out, **Sign out** and **Sign out everywhere**; under **Passkeys**, the passkeys that sign in instead of the password, each with its name and its last use, with **Add a passkey**, which asks for the password and then the device's unlock; under **About you**, in a column of its own on the desktop, the notes about the person, which the assistant, the search for things that could replace each other and Before you buy read, as rows edited in place, with **Add a note** and **Save**; and under **AI use** the statistics of every billed call of this account, recognition, embeddings, chat, the search for things that could replace each other, Before you buy, the refresh of the functions and the dictation: the days, the number of requests, and the total and average cost and tokens, with the dictation's part under them, **Dictation · N requests** with its cost and tokens, or *No dictation yet.*, and the privacy checks' part, **Privacy checks · N requests**, one per photo, then **Show what each AI request cost**, on by default, which hides the price under every answer, turn, recognition and start once unchecked. Under **Functions**, **Refresh functions** asks the chat model, once per thing whose record it has not read, what the thing can do, with the progress and then the result under the button; a thing's functions show as chips on its page. **Delete catalog** closes the Account section's buttons. It asks for the password, naming how many things go, and then the account is gone with its items, photos and statistics, and the start screen comes back. Keep it for the end: the name and the password open nothing from then on.

6. **Decluttering.** Ask **"Help me declutter."** The assistant searches the whole catalog: the vectors of the things' functions propose the pairs that may do the same job, and the chat model judges each pair from the things' notes, their use and the notes about the owner, behind "Comparing your things: N of M pairs." with the time left. The pairs that step 3 compared take no new call. The groups should hold the planted targets of [backend/seed/README.md](../backend/seed/README.md#the-answer-key), each marked *Could go*: the duffel beside the backpack, the field jacket beside the trench coat, the stovetop kettle beside the electric kettle, and the over-ear headphones beside the earbuds. The three traps, two pool towels, a second laptop charger and a winter parka, should have no *Could go*. When the search had no time for every pair, the line under the groups says how many wait, and asking again goes on with them.
   - Press *Rethink* on the duffel and *Loved* on the backpack: the button stays pressed, and pressing it again clears the mark. A thing marked *Loved* is never offered to go, and one marked *Rethink* is left out of the next search. The card of a thing has the same two buttons.
   - **Your things** in the ⋮ menu then shows the chips *Loved* and *To rethink* before the categories, and the marked things carry their mark in the photo's corner. Press *To rethink*: the duffel alone. Nothing leaves the catalog but by the bin of a thing's card.

7. **Before you buy.** **Before you buy** in the ⋮ menu opens the camera at once, a file picker on the desktop. Photograph a product, in a shop or on another screen, such as a shop's page of an electric kettle. Behind the line "Looking for what you could buy on your photo…", the recognition lists the things on it that one could buy, each with a marker on the photo and a row, with its price from the page when it shows one. Pick the kettle and press **Think it over**, or wait, when it is the only thing found, which starts at once: behind the line "Looking through what you own like it… this can take up to two minutes.", the session opens on the thing and the agent's first turn, which should name the seed's two kettles, the electric one and the stovetop one, each cited, and ask what a third would do that those don't.
   - Answer that you want a kettle for the office, a need that the two at home do not cover: a good reason, and the agent should say so and argue no further. Answer instead that it looks nicer, and it should bring up the cost per use, waiting a few days, or letting one of the two go. **I don't need it** or **Still wanna buy** closes the session, and its page then says what you decided.
   - The chat starts the same session without a photo: ask **"I'm thinking of buying an electric kettle."** The reply cites the kettles you own and judges nothing, and **Think it over** under it opens the session on the kettle as the conversation described it. The way back leads to the chat as you left it: the server keeps the conversation.

8. **Failures, if you like.** Each one keeps the app usable:
   - On the start screen, a wrong password: "The name or the password isn't right." After five in a row, the next one says "Too many wrong passwords in a row. Wait a few minutes and try again." for a minute, and a right one works again after it.
   - A file that is not an image as the photo: "Photo capture failed", and the chat stays.
   - A photo with personal data: pick `backend/evals/privacy/images/parcel-label.png`, a drawing of a parcel's label with a made-up name and address, in the capture or in an item's photo editor. The capture says what the privacy check found, such as "This photo shows personal data: a person's name and an address.", with how to retake it, **Try again** and **Use another photo**, and recognizes nothing; the photo editor shows **Photo not accepted** and keeps the item's photo. Nothing is saved either way.
   - Stop the backend, send a message: "Can't reach the Loot Explorer server", with **Try again**. Start the backend again and try again: the answer arrives.

9. **Afterwards.** Everything the demonstration stored is in `backend/data/`, which is gitignored: the database, `loot-explorer.db`, and the photos, in `photos/`. With the server stopped, deleting the directory deletes it all, and the migrations make a new database. To remove the demo catalog alone, delete it from Settings, or keep it for the next demonstration.

## What spends credits

Every model call goes through the backend, with the key in `backend/.env`, and each billed call is recorded for the account, so Settings shows the total. The costs of the journey of 2026-09-27, that of the privacy check as its eval of 2026-10-21 measured it, and those of Before you buy as the smoke run of 2026-10-20 measured them, the smoke run on the seed catalog and a small photo of seven things:

| Step | Calls | Cost |
|------|-------|-----:|
| The knowledge base | 2 embedding requests | under $0.001 |
| The seed catalog | 1 embedding request | about $0.0002 |
| The privacy check of a photo, before each recognition and for the photo editor | 1 model call | $0.00053 |
| A recognition of the demo photo | 1 model call | $0.026 |
| The duplicate check of the recognized items | 1 embedding request | under $0.001 |
| Saving the recognized items | 1 embedding request per item | under $0.001 |
| A question to the assistant | 2 to 3 model calls and an embedding per search | under $0.002 |
| The search for things that could replace each other | the assistant's calls, then 1 model call per 20 new pairs, up to 12 a search | $0.05 for the seed's 234 pairs, in each of the replaceable eval's three runs judged by the chat model |
| A recognition on the prompt of Before you buy | 1 model call | $0.0041 for seven things |
| The start of a Before you buy session, and a turn | 1 embedding request and the opening turn, then 1 to 3 model calls and an embedding per search per turn | $0.0019 for the start and a turn of two model calls and one search |

## Where to look next

- [architecture.md](architecture.md): how it works, the evaluation results and the known limits
- The results folders under `backend/evals/*/results/`, the author's eval runs, which [testing.md](testing.md) reads
- [backlog.md](backlog.md): the gates of going live, the provisional decisions and the deferred work
- `backend/openapi.json`: the API contract, which `http://127.0.0.1:8000/docs` shows while the server runs
