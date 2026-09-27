export const routes = {
  home: '/',
  assistant: '/assistant',
  inventory: '/inventory',
  inventoryCapture: '/inventory/capture',
  inventoryItem: (id: string) => `/inventory/item/${id}`,
  settings: '/settings',
} as const;
