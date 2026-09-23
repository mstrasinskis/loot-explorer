💰 Saccus PRD

#1. Introduction
##1.1 Project Name
saccus (working title; alternatives: Lessory, Lessventory, Unventory, clutteromon).
##1.2 Goal
To help users manage with fewer belongings.
##1.3 Brief Description
This is a web application with no classic backend processing or server storage. The server only returns static content, and all data is stored locally in the browser's storage.
The app allows users to:
* Enter and store ideally all items they own.
* Add items via images (single or multiple items per image), with the app auto-generating titles and descriptions.
* Search for items by description (e.g., "red sweater").
* Calculate the monthly ownership cost for each item.
* View general statistics: total number of items, total value (excluding outliers like apartments), and average item cost.
* View top favorite items based on a "love" parameter, using monthly cost as a tie-breaker.
* View a heart-shaped chart showing quantity/value by "love" level.
* Support auto-generated categories ordered by probability.

##1.4 Users
Primarily built for the author as a non-commercial product, but ultimately designed so anyone with a smartphone can easily catalog their belongings by taking photos.

#2. PoC (Completed)
The Proof of Concept is complete, confirming that items can be recognized from photos using an AI vision API. The app now accesses recognition models through OpenRouter.

#3. What is included in the MVP
The goal of the first version is to allow users to create and edit their item list. The primary focus is on adding items via photo, as this is the most critical feature. All functionality must be covered by manually run E2E tests.
1. **Add items by photo** — the main use case where one photo generates 0-to-many items. Users can review a list of found items, choose to add/ignore them, and edit titles, descriptions, dates, and prices.
2. **Store items in local browser memory** (using IndexedDB due to heavy photo data).
3. **Manually add items**.
4. **View all items** (this will act as the temporary main screen).
5. **View single item details**.
6. **Edit a single item** (title, description, date, price).
7. **Delete an item**.

#4. Technical Details
* All data is stored on the client side; the server only serves static files to avoid legal issues.
* **API Integration:** Use OpenRouter with a configurable model; default to `google/gemini-3.5-flash-lite`.
* API Secret Keys must be stored strictly locally.
* No user accounts.
* **Core Stack:** React, TypeScript, TanStack Query, Zustand.
* **Frontend/Build Stack:** Vite and React Router (ensuring a static SPA).
* **Database Wrapper:** `Dexie.js` (or `idb`) to wrap IndexedDB for reliable photo and item storage.
* **Architectural Rule:** Never use Camera or IndexedDB APIs directly inside React components; always abstract them into custom hooks (e.g., `useCamera`) or utility services. 
* **Testing:** Playwright for E2E tests.
* **Later phases:** Offline support (Service Worker + Cache API), Capacitor for mobile, and a low probability of migrating to React Native.

#5. Terms and Definitions
* **item:** a user's belonging.
* **User language:** The target UI language and the input/output language used in API prompts for generating names.
* **Monthly ownership cost (МСВ):** Purchase cost / months since acquisition + YMP.
* **Categories:** Auto-generated via AI prompts; users cannot manually edit them.
* **Auto-generation:** Generating content via prompts to the AI API.

#6. User Flows
1. **Add items by photo (Happy path only)** — Click the "Add by new photo" button.
2. Opens the device camera. If unsupported, display a standard **alert** modal.
3. User takes a photo.
4. Resize the photo to a maximum of 1000x1000px to optimize it.
5. Send the optimized photo through OpenRouter to recognize items and return their bounding boxes.
6. Present a list of found items to the user. Each item shows a label, an image cropped by the bounding box, and an "Ignore" button.
7. The user can adjust details and click "Insert" at the bottom of the list to save.

#7. Data and Entities
* **User:** 
  * Language.
  * OpenRouter API key.
* **Item:** 
  * Fields have "manual", "auto", and "ui" prefixes/postfixes to manage user overrides versus AI generation.
  * `Id`: uuid.
  * `Title auto` / `Title manual` / `Title ui`.
  * `Description auto` / `Description manual` / `Description ui`.
  * `Category auto`.
  * `Photo`: Image of the item stored as binary or base64.
  * `Date`: Approximate purchase date.
  * `Purchase price`: Cost in abstract units.
  * `Yearly maintenance price (YMP)`: Optional annual upkeep cost.

#8. Features NOT Included in MVP
* Categories.
* Export/import all data to a file.
* "Love" parameter (0 to 3 hearts) and related sorting/onboarding prompts.
* Declutter management settings.
* Displaying build version/hash on the site.
* Mascot-based UI (Office 95 style).
* "Do I need this?" feature to prevent duplicate purchases.
* Yearly Maintenance Price (YMP) logic.
* Adding a single item from a photo containing multiple items (e.g., a box).
* Prompt caching.
* Remaining warranty.
* Free details/description.
* Exporting items/overviews as an image.
* Sub-folders for organization.
* Reminders for loaned items.
* Value by category.
* Export report (PDF/CSV) for home insurance.
* Adding multiple photos per item.
* Storage zones (house/room/garage).
* Cloning items.

#9. Open Requirements (TBD)
* Maximum number of items.
* Error handling.
* Pagination.
* Bug report interface.
* GDPR compliance and user data export.
* Localization.
* Backups, crash recovery, and rollback after updates.
* Browser stack, loading states, empty states, error states, success states.
* Logging, monitoring, CI/CD, metrics, and documentation.
