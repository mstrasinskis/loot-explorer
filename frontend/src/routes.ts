export const routes = {
  home: '/',
  inventory: '/inventory',
  inventoryCapture: '/inventory/capture',
  inventoryItem: (id: string) => `/inventory/item/${id}`,
  settings: '/settings',
} as const;
