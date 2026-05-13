export const routes = {
  home: '/',
  inventory: '/inventory',
  inventoryCapture: '/inventory/capture',
  inventoryItem: (id: string) => `/inventory/item/${id}`,
  quests: '/quests',
  skills: '/skills',
  settings: '/settings',
} as const;
