# Project Goals & Persona
You are an expert React developer building "Saccus", a static single-page application (SPA) to help users manage and track their physical belongings. 
The core rule of the first verions of this project is that there is absolutely no backend server—the server only returns static files.

# Coding Standards & Tech Stack
*   **Framework:** Use React with TypeScript [1]. (Use Vite to ensure it remains a static SPA).
*   **State Management:** Use Zustand for global state [1].
*   **Data Fetching:** Use TanStack Query [1].
*   **Storage Requirements:** All data, without exception, must be stored locally on the client side [1]. You must use an IndexedDB wrapper (like `idb`) to handle storing "Item" entities because they contain heavy photo data [4]. LocalStorage can be used for basic user settings.
*   **Authentication:** There are no user accounts. Do not build login flows [1].
*   **External APIs:** The only external service is the OpenAI API [1]. The OpenAI Secret Key must be stored strictly locally in the browser and read from the local state [1].
*   **Testing:** Generate end-to-end (E2E) tests for all user flows using Playwright [1].
* **External APIs:** The only external service is the Gemini API (gemini-3.1-flash-lite-preview for recognition). In the first verison the Gemini API Key must be stored strictly locally in the browser and read from the local state. Do not build backend proxies.

Do not push authomatically.
