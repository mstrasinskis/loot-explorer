# AGENTS.md — frontend/src/features/settings

The code map of `src/features/settings/`. [frontend/AGENTS.md](../../../AGENTS.md) holds the frontend's commands and rules, and this file never repeats them.

## Code map

- `Settings.tsx`: the sections of `/settings`. The Account and Passkeys sections come from `auth/`.
- `SettingsProfileSection.tsx`: About you, the notes about the person, through `useProfile()` and `useSaveProfile()` in `profileApi.ts`, `GET` and `PUT /api/profile`. The form starts from the notes as loaded and from the saved ones after each save. A refetch in between, such as an import's, shows its notes only while nothing is changed, so nothing typed is lost. A note with the source `decluttering`, from the sessions of an earlier version, is marked while its text stays.
- `SettingsAiStatsSection.tsx`: AI use.
  - *Answers*, the chat mode, comes from `chatMode` of `GET /api/accounts/me` and hides when it is null, an instance that offers no choice. `useSetChatMode()` in `src/features/auth/accountApi.ts` shows the new mode at once and the old one again when the save fails ([ADR-0038](../../../../docs/adr/0038-quick-and-thorough-chats.md)).
  - The totals come from `useUsage()` in `usageApi.ts`, `GET /api/usage`, with dictation's part apart. The checkbox sets `showAiCosts` in `useUserStore`, which every cost line of the app follows.
- `SettingsFunctionsSection.tsx`: *Refresh functions*, `POST /api/functions/refresh` through `useRefreshFunctions()` in `functionsApi.ts`, over `apiRequestEvents()`, with each thing's progress as its event arrives.
- `SettingsCatalogSection.tsx`: *Export catalog*, a link with `download` to `CATALOG_EXPORT_URL` in `catalogArchiveApi.ts`, `GET /api/catalog/export`, which the browser streams to the disk under the server's file name and whose failure it shows itself, and *Import* and *Replace catalog*, `POST /api/catalog/import`, the second with `replace=true`, through `useImportCatalog()`.
- `SettingsVersionSection.tsx`: the server's version and its *Source code* link, from `GET /api/health` through `useAppVersion()` in `versionApi.ts`, which needs no sign-in. `useBackgroundBlurOffered()` there reads the same answer's `backgroundBlur`, by which the card and the capture review show the blur's buttons.
- A run settles by invalidating what it changed, after a failure too: the refresh the item queries and the usage, the import the item queries, the profile, the account and the usage.
