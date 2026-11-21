/**
 * Cuts the sample catalog's photos for the README's pictures out of the demo scenes and copies the
 * seed's photos beside them, into `photos/`. The pictures use the committed files, so this runs
 * only when the list below changes: `node screenshots/cut-photos.ts` in `frontend/`. Chromium
 * crops and encodes them, so the result does not depend on an image tool of the machine.
 */
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { chromium } from '@playwright/test';

const REPOSITORY = path.join(import.meta.dirname, '..', '..');
const OUTPUT = path.join(import.meta.dirname, 'photos');
const MAX_SIDE = 480;
const QUALITY = 0.82;

type Box = [x0: number, y0: number, x1: number, y1: number];

/** A part of a demo scene, in the scene's pixels. */
const CUTS: Record<string, { scene: string; box: Box }> = {
  'yellow-rain-jacket': { scene: 'outerwear-rain-01', box: [318, 62, 482, 262] },
  'olive-field-jacket': { scene: 'outerwear-rain-01', box: [445, 70, 595, 290] },
  'plaid-wool-scarf': { scene: 'outerwear-rain-01', box: [1115, 120, 1235, 330] },
  'brown-leather-gloves': { scene: 'outerwear-rain-01', box: [500, 560, 630, 625] },
  'green-rain-boots': { scene: 'outerwear-rain-01', box: [515, 660, 655, 865] },
  'brown-hiking-boots': { scene: 'outerwear-rain-01', box: [785, 720, 925, 860] },
  'black-chelsea-boots': { scene: 'outerwear-rain-01', box: [980, 718, 1120, 868] },
  'electric-kettle': { scene: 'kitchen-01', box: [85, 22, 305, 245] },
  'red-stovetop-kettle': { scene: 'kitchen-01', box: [340, 25, 548, 245] },
  'french-press': { scene: 'kitchen-01', box: [592, 25, 745, 228] },
  'moka-pot': { scene: 'kitchen-01', box: [758, 52, 940, 250] },
  'pour-over-dripper': { scene: 'kitchen-01', box: [990, 25, 1165, 250] },
  'drip-coffee-maker': { scene: 'kitchen-01', box: [1185, 5, 1405, 290] },
  'cast-iron-skillet': { scene: 'kitchen-01', box: [885, 262, 1255, 520] },
  'nonstick-frying-pan': { scene: 'kitchen-01', box: [1225, 265, 1515, 475] },
  'carbon-steel-wok': { scene: 'kitchen-01', box: [0, 485, 430, 715] },
  'chefs-knife-set': { scene: 'kitchen-01', box: [465, 530, 790, 685] },
  'bamboo-cutting-board': { scene: 'kitchen-01', box: [1195, 710, 1530, 985] },
  'silver-laptop': { scene: 'home-office-01', box: [320, 32, 662, 262] },
  'over-ear-headphones': { scene: 'home-office-01', box: [1280, 400, 1478, 570] },
  'mechanical-keyboard': { scene: 'home-office-01', box: [600, 322, 1000, 508] },
  'black-laptop-backpack': { scene: 'bags-luggage-01', box: [40, 305, 290, 585] },
  'canvas-weekender-duffel': { scene: 'bags-luggage-01', box: [1140, 30, 1510, 295] },
  'navy-carry-on-suitcase': { scene: 'bags-luggage-01', box: [385, 30, 780, 300] },
  'white-teapot': { scene: 'household-01', box: [1240, 110, 1465, 265] },
  'gray-felt-slippers': { scene: 'household-01', box: [1030, 675, 1250, 945] },
  'blue-throw-blanket': { scene: 'household-01', box: [710, 640, 1020, 935] },
};

/** The seed's photos, by the seed item's number, which are small enough as they are. */
const SEED_PHOTOS: Record<string, number> = {
  'beige-trench-coat': 8,
  'blue-denim-jacket': 9,
  'green-cable-knit-sweater': 12,
  'blue-straight-leg-jeans': 16,
  'navy-umbrella': 22,
  'acoustic-guitar': 39,
  'cordless-drill': 54,
};

/** The capture's photo: a whole scene, made smaller. */
const CAPTURE_SCENE = { scene: 'outdoor-hobby-01', file: 'capture-scene.jpg', maxSide: 1280 };

const browser = await chromium.launch();
const page = await browser.newPage();

/** The scene's part in `box`, or all of it, no larger than `maxSide`, as JPEG bytes. */
const cut = async (scene: string, box: Box | null, maxSide: number): Promise<Buffer> => {
  const png = readFileSync(path.join(REPOSITORY, 'demo-stuff', `${scene}.png`));
  const dataUrl = await page.evaluate(
    async ({ source, box, maxSide, quality }) => {
      const image = new Image();
      image.src = source;
      await image.decode();
      const [x0, y0, x1, y1] = box ?? [0, 0, image.naturalWidth, image.naturalHeight];
      const scale = Math.min(1, maxSide / Math.max(x1 - x0, y1 - y0));
      const canvas = document.createElement('canvas');
      canvas.width = Math.round((x1 - x0) * scale);
      canvas.height = Math.round((y1 - y0) * scale);
      const context = canvas.getContext('2d');
      if (!context) throw new Error('No 2D context');
      context.imageSmoothingQuality = 'high';
      context.drawImage(image, x0, y0, x1 - x0, y1 - y0, 0, 0, canvas.width, canvas.height);
      return canvas.toDataURL('image/jpeg', quality);
    },
    { source: `data:image/png;base64,${png.toString('base64')}`, box, maxSide, quality: QUALITY },
  );
  return Buffer.from(dataUrl.slice(dataUrl.indexOf(',') + 1), 'base64');
};

mkdirSync(OUTPUT, { recursive: true });
for (const [name, { scene, box }] of Object.entries(CUTS)) {
  writeFileSync(path.join(OUTPUT, `${name}.jpg`), await cut(scene, box, MAX_SIDE));
}
for (const [name, number] of Object.entries(SEED_PHOTOS)) {
  const seedId = `5eed0000-0000-4000-8000-${String(number).padStart(12, '0')}`;
  copyFileSync(
    path.join(REPOSITORY, 'backend', 'seed', 'photos', `${seedId}.jpg`),
    path.join(OUTPUT, `${name}.jpg`),
  );
}
writeFileSync(
  path.join(OUTPUT, CAPTURE_SCENE.file),
  await cut(CAPTURE_SCENE.scene, null, CAPTURE_SCENE.maxSide),
);
await browser.close();
