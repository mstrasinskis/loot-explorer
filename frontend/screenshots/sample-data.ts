/**
 * The sample account behind the README's pictures: one catalog, written by hand, with the
 * conversation, the decluttering session and the Before you buy session that its things take part
 * in, and the answer to the capture's recognition. No model wrote any of it.
 */
import { readFileSync } from 'node:fs';
import path from 'node:path';
import type { components } from '../src/api/schema.gen';
import { makeApiItem } from '../tests/utils/item-utils';

type ApiItem = components['schemas']['Item'];
type AssistantConversation = components['schemas']['AssistantConversation'];
type BeforeYouBuySession = components['schemas']['BeforeYouBuySession'];
type DeclutteringSession = components['schemas']['DeclutteringSession'];
type DeclutteringSessionSummary = components['schemas']['DeclutteringSessionSummary'];
type DetectedItem = components['schemas']['DetectedItem'];
type RecognizeResponse = components['schemas']['RecognizeResponse'];
type TrialList = components['schemas']['TrialList'];
type Usage = components['schemas']['Usage'];

export const PHOTOS_DIR = path.join(import.meta.dirname, 'photos');
export const CAPTURE_SCENE = path.join(PHOTOS_DIR, 'capture-scene.jpg');

/** The moment that every picture is taken at: Thursday, 12 November 2026, 9:30 UTC. */
export const NOW = Date.UTC(2026, 10, 12, 9, 30);
const HOUR = 60 * 60 * 1000;
const DAY = 24 * HOUR;

const day = (isoDay: string): number => Date.parse(`${isoDay}T12:00:00Z`);

/** A fixed UUID, so that two runs make the same pictures. */
const sampleId = (kind: number, number: number): string =>
  `5a3e1e00-0000-4000-8${kind}00-${String(number).padStart(12, '0')}`;

type Thing = {
  /** The photo's file in `photos/`, without its extension. */
  photo: string;
  name: string;
  category: ApiItem['category'];
  colors: ApiItem['colors'];
  price: number;
  /** The day it was bought, or null when it is unknown. */
  bought: string | null;
  upkeep?: number;
  daysBetweenUses: number;
  notes: string[];
  functions: string[];
};

// Newest first, as the catalog page shows them by default.
const THINGS: Thing[] = [
  {
    photo: 'yellow-rain-jacket',
    name: 'Yellow rain jacket',
    category: 'clothing',
    colors: ['yellow'],
    price: 95,
    bought: '2025-03-22',
    daysBetweenUses: 14,
    notes: [
      'A lightweight hooded shell in coated nylon, with taped seams and a storm flap over the zipper.',
      'It keeps out heavy rain but adds little warmth, so it goes over a sweater in the cold.',
    ],
    functions: ['keeps out heavy rain', 'packs into a backpack', 'layers over a sweater'],
  },
  {
    photo: 'french-press',
    name: 'French press',
    category: 'kitchen',
    colors: ['black', 'transparent'],
    price: 35,
    bought: '2024-06-10',
    daysBetweenUses: 3.5,
    notes: [
      'A 1-liter press with a glass carafe, a black frame and a steel mesh plunger.',
      'It makes four cups of coffee at a time, on weekends and when friends come over.',
    ],
    functions: ['brews coffee for four', 'steeps loose tea'],
  },
  {
    photo: 'black-laptop-backpack',
    name: 'Black laptop backpack',
    category: 'bags',
    colors: ['black'],
    price: 85,
    bought: '2023-08-26',
    daysBetweenUses: 2,
    notes: [
      'A 22-liter daypack in black water-resistant polyester, with a padded laptop sleeve and two side pockets.',
      'It carries the laptop and a lunch box on office days.',
    ],
    functions: ['carries a laptop padded', 'holds lunch and a jacket', 'keeps light rain off'],
  },
  {
    photo: 'green-cable-knit-sweater',
    name: 'Green cable-knit sweater',
    category: 'clothing',
    colors: ['green'],
    price: 0,
    bought: '2024-12-24',
    daysBetweenUses: 7,
    notes: [
      'A heavyweight pullover hand-knitted from forest-green wool in a cable pattern.',
      'The dense knit traps heat, so it is one of the warmest layers for cold days.',
      'It was a gift and gets washed by hand in cold water.',
    ],
    functions: ['traps heat on cold days', 'warms as a layer'],
  },
  {
    photo: 'carbon-steel-wok',
    name: 'Carbon-steel wok',
    category: 'kitchen',
    colors: ['black'],
    price: 45,
    bought: '2022-02-14',
    daysBetweenUses: 182.63,
    notes: [
      'A 35 cm carbon-steel wok with a round base, a long handle and a dark seasoned patina.',
      'It came with a stir-fry phase and now hangs on the rail above the stove.',
    ],
    functions: ['stir-fries at high heat', 'sears meat and vegetables', 'deep-fries in less oil'],
  },
  {
    photo: 'over-ear-headphones',
    name: 'Over-ear headphones',
    category: 'electronics',
    colors: ['black'],
    price: 249,
    bought: '2023-11-24',
    daysBetweenUses: 2,
    notes: [
      'Over-ear Bluetooth headphones in matte black with noise cancellation and a folding headband.',
      'They block out the noise of trains and open offices, and the microphones handle calls.',
    ],
    functions: ['cancels noise on trains', 'plays music over Bluetooth', 'takes calls'],
  },
  {
    photo: 'beige-trench-coat',
    name: 'Beige trench coat',
    category: 'clothing',
    colors: ['beige'],
    price: 180,
    bought: '2022-10-08',
    upkeep: 15,
    daysBetweenUses: 7,
    notes: [
      'A knee-length trench coat in water-resistant cotton gabardine, with a double row of buttons and a belt.',
      'The tight weave sheds light rain and blocks wind on cool spring and autumn days.',
    ],
    functions: ['sheds light rain', 'blocks wind on cool days', 'layers over a sweater'],
  },
  {
    photo: 'red-stovetop-kettle',
    name: 'Red stovetop kettle',
    category: 'kitchen',
    colors: ['red', 'black'],
    price: 40,
    bought: '2019-11-16',
    daysBetweenUses: 30.44,
    notes: [
      'A 2-liter stovetop kettle in red enamel with a black handle and a whistle on the spout.',
      'It boils water for a hot-water bottle on cold nights.',
    ],
    functions: ['heats water on a hob', 'whistles when ready', 'fills a hot-water bottle'],
  },
  {
    photo: 'black-chelsea-boots',
    name: 'Black Chelsea boots',
    category: 'footwear',
    colors: ['black'],
    price: 165,
    bought: '2023-10-21',
    upkeep: 10,
    daysBetweenUses: 3.5,
    notes: [
      'Ankle-high Chelsea boots in black leather with elastic sides and a grippy rubber sole.',
      'They slip on without laces and keep feet dry on wet pavements.',
    ],
    functions: ['keeps feet dry on pavements', 'slips on without laces'],
  },
  {
    photo: 'blue-throw-blanket',
    name: 'Blue throw blanket',
    category: 'textiles',
    colors: ['blue'],
    price: 59,
    bought: '2023-11-18',
    daysBetweenUses: 2,
    notes: [
      'A soft cotton throw in deep blue with long fringes at both ends.',
      'It lies on the sofa for chilly evenings with a book or a film.',
    ],
    functions: ['warms on chilly evenings', 'covers the sofa'],
  },
  {
    photo: 'acoustic-guitar',
    name: 'Acoustic guitar',
    category: 'hobbies',
    colors: ['beige'],
    price: 399,
    bought: '2019-06-15',
    upkeep: 25,
    daysBetweenUses: 30.44,
    notes: [
      'A full-size steel-string guitar with a spruce top in a natural finish and a black pickguard.',
      'It gets played now and then to practice chords, and it gets new strings twice a year.',
    ],
    functions: ['plays chords and songs'],
  },
  {
    photo: 'moka-pot',
    name: 'Moka pot',
    category: 'kitchen',
    colors: ['silver', 'black'],
    price: 30,
    bought: '2021-05-02',
    daysBetweenUses: 7,
    notes: [
      'A six-cup aluminum moka pot with a black heat-resistant handle.',
      'It makes strong coffee on the hob in about five minutes.',
    ],
    functions: ['brews strong coffee on a hob', 'makes coffee for three'],
  },
  {
    photo: 'plaid-wool-scarf',
    name: 'Plaid wool scarf',
    category: 'accessories',
    colors: ['green', 'navy'],
    price: 45,
    bought: null,
    daysBetweenUses: 7,
    notes: [
      'A long wool scarf in a green, navy and cream plaid with fringed ends.',
      'It wraps twice around the neck on cold mornings.',
    ],
    functions: ['warms the neck', 'adds color to a coat'],
  },
  {
    photo: 'canvas-weekender-duffel',
    name: 'Canvas weekender duffel',
    category: 'bags',
    colors: ['beige', 'brown'],
    price: 65,
    bought: '2021-04-10',
    daysBetweenUses: 91.31,
    notes: [
      'A 40-liter weekender in sand cotton canvas with brown leather handles and a shoulder strap.',
      'It packs for two or three nights away and squashes flat on the wardrobe shelf.',
    ],
    functions: ['packs for a few nights', 'carries over the shoulder', 'squashes flat for storage'],
  },
  {
    photo: 'cast-iron-skillet',
    name: 'Cast-iron skillet',
    category: 'kitchen',
    colors: ['black'],
    price: 40,
    bought: '2020-09-05',
    daysBetweenUses: 3.5,
    notes: [
      'A 26 cm cast-iron skillet with a short handle and two pouring lips.',
      'It holds heat well, so meat and vegetables brown evenly, and it goes into the oven.',
    ],
    functions: ['sears at high heat', 'goes into the oven', 'keeps heat for even browning'],
  },
  {
    photo: 'blue-denim-jacket',
    name: 'Blue denim jacket',
    category: 'clothing',
    colors: ['blue'],
    price: 79,
    bought: '2023-04-15',
    daysBetweenUses: 7,
    notes: [
      'A trucker-style jacket in mid-blue cotton denim with metal buttons and two chest pockets.',
      'It is a light layer for mild days.',
    ],
    functions: ['layers lightly on mild days', 'goes with casual clothes'],
  },
  {
    photo: 'green-rain-boots',
    name: 'Green rain boots',
    category: 'footwear',
    colors: ['green'],
    price: 60,
    bought: '2026-03-24',
    daysBetweenUses: 30.44,
    notes: [
      'Tall rubber boots in dark green with a lug-treaded sole and a buckle strap at the calf.',
      'They are waterproof up to the knee, for muddy parks and flooded paths.',
    ],
    functions: ['keeps feet dry in puddles', 'wades through mud'],
  },
  {
    photo: 'silver-laptop',
    name: 'Silver 13-inch laptop',
    category: 'electronics',
    colors: ['silver'],
    price: 1099,
    bought: '2024-02-02',
    daysBetweenUses: 1,
    notes: [
      'A 13-inch laptop in silver aluminum, thin and light enough for a backpack.',
      'It is the everyday computer for work and travel.',
    ],
    functions: ['runs work apps', 'travels in a backpack'],
  },
  {
    photo: 'white-teapot',
    name: 'White teapot',
    category: 'kitchen',
    colors: ['white'],
    price: 28,
    bought: '2020-01-11',
    daysBetweenUses: 1,
    notes: [
      'A round porcelain teapot in glossy white that holds about 1.2 liters.',
      'It brews loose-leaf tea every morning.',
    ],
    functions: ['brews loose-leaf tea', 'serves four cups'],
  },
  {
    photo: 'navy-umbrella',
    name: 'Navy umbrella',
    category: 'accessories',
    colors: ['navy'],
    price: 35,
    bought: '2024-11-02',
    daysBetweenUses: 14,
    notes: [
      'A full-size stick umbrella with a navy canopy on a fiberglass frame that bends in gusts.',
      'It hangs by the front door for rainy commutes.',
    ],
    functions: ['keeps rain off a person', 'covers a backpack too', 'bends in gusts'],
  },
  {
    photo: 'olive-field-jacket',
    name: 'Olive field jacket',
    category: 'clothing',
    colors: ['olive'],
    price: 110,
    bought: '2024-09-21',
    daysBetweenUses: 7,
    notes: [
      'A hip-length field jacket in olive cotton twill with four flap pockets and a drawstring waist.',
      'A thin quilted lining keeps out wind on cool, damp days.',
    ],
    functions: ['keeps out wind', 'warms on cool damp days', 'goes over a sweater'],
  },
  {
    photo: 'nonstick-frying-pan',
    name: 'Nonstick frying pan',
    category: 'kitchen',
    colors: ['black'],
    price: 39,
    bought: '2025-04-12',
    daysBetweenUses: 2,
    notes: [
      'A 28 cm aluminum frying pan with a nonstick coating and a handle that stays cool.',
      'It handles eggs, pancakes and quick stir-fries with very little oil.',
    ],
    functions: ['fries eggs and pancakes', 'cooks with little oil', 'works on induction'],
  },
  {
    photo: 'gray-felt-slippers',
    name: 'Gray felt slippers',
    category: 'footwear',
    colors: ['gray'],
    price: 35,
    bought: '2023-12-01',
    daysBetweenUses: 1,
    notes: [
      'Wool felt slippers in heather gray with a soft lining and a thin sole.',
      'They stay by the bed and keep feet warm on cold floors.',
    ],
    functions: ['warms feet indoors'],
  },
  {
    photo: 'mechanical-keyboard',
    name: 'Mechanical keyboard',
    category: 'electronics',
    colors: ['black'],
    price: 89,
    bought: '2024-02-20',
    daysBetweenUses: 1,
    notes: [
      'A full-size mechanical keyboard in black with tactile switches and a USB-C cable.',
      'It sits on the desk at home in front of the laptop.',
    ],
    functions: ['types with tactile keys', 'connects over USB-C'],
  },
  {
    photo: 'pour-over-dripper',
    name: 'Pour-over dripper',
    category: 'kitchen',
    colors: ['white', 'transparent'],
    price: 32,
    bought: '2022-07-09',
    daysBetweenUses: 30.44,
    notes: [
      'A white ceramic pour-over dripper on a glass carafe for two cups.',
      'It makes filter coffee with paper filters.',
    ],
    functions: ['brews filter coffee', 'makes two cups at a time'],
  },
  {
    photo: 'brown-leather-gloves',
    name: 'Brown leather gloves',
    category: 'accessories',
    colors: ['brown'],
    price: 45,
    bought: '2022-11-26',
    daysBetweenUses: 7,
    notes: [
      'Slim gloves in brown leather with a warm fleece lining.',
      'They are worn on cold commutes and winter evenings.',
    ],
    functions: ['warms the hands', 'keeps wind out of sleeves'],
  },
  {
    photo: 'navy-carry-on-suitcase',
    name: 'Navy carry-on suitcase',
    category: 'bags',
    colors: ['navy'],
    price: 149,
    bought: '2023-05-02',
    daysBetweenUses: 91.31,
    notes: [
      'A cabin-size soft suitcase in navy nylon with a front pocket and four spinner wheels.',
      'It fits an overhead bin and goes on weekend trips and short work travel.',
    ],
    functions: ['carries clothes for a trip', 'rolls on spinner wheels', 'fits an overhead bin'],
  },
  {
    photo: 'blue-straight-leg-jeans',
    name: 'Blue straight-leg jeans',
    category: 'clothing',
    colors: ['blue'],
    price: 69,
    bought: '2024-01-27',
    daysBetweenUses: 3.5,
    notes: [
      'Five-pocket jeans in medium-weight blue denim with a straight leg.',
      'They are the most-worn pair and go with anything from a T-shirt to a blazer.',
    ],
    functions: ['goes with any top', 'serves as everyday trousers'],
  },
  {
    photo: 'electric-kettle',
    name: 'Electric kettle',
    category: 'kitchen',
    colors: ['white'],
    price: 45,
    bought: '2023-01-07',
    daysBetweenUses: 0.25,
    notes: [
      'A cordless 1.7-liter kettle in white plastic with a water window and a swivel base.',
      'It boils water for tea several times a day and switches off by itself.',
    ],
    functions: ['boils water fast', 'switches off when boiled', 'makes tea and coffee'],
  },
  {
    photo: 'brown-hiking-boots',
    name: 'Brown hiking boots',
    category: 'footwear',
    colors: ['brown'],
    price: 140,
    bought: '2021-08-14',
    daysBetweenUses: 30.44,
    notes: [
      'Mid-height hiking boots in brown leather and suede with a lugged sole.',
      'They go on day hikes and muddy walks.',
    ],
    functions: ['grips on trails', 'supports the ankles'],
  },
  {
    photo: 'chefs-knife-set',
    name: 'Kitchen knife set',
    category: 'kitchen',
    colors: ['silver', 'black'],
    price: 89,
    bought: '2021-03-20',
    daysBetweenUses: 1,
    notes: [
      "A chef's knife, a bread knife and a paring knife in stainless steel with black handles.",
      'They get sharpened twice a year.',
    ],
    functions: ['chops and slices', 'cuts bread', 'peels and trims'],
  },
  {
    photo: 'cordless-drill',
    name: 'Cordless drill',
    category: 'tools',
    colors: ['yellow', 'black'],
    price: 119,
    bought: '2022-09-10',
    daysBetweenUses: 91.31,
    notes: [
      'A compact 18-volt drill driver in yellow and black with a keyless chuck.',
      'It drills holes for shelves and drives screws when assembling furniture.',
    ],
    functions: ['drills holes in walls', 'drives screws'],
  },
  {
    photo: 'bamboo-cutting-board',
    name: 'Bamboo cutting board',
    category: 'kitchen',
    colors: ['beige'],
    price: 25,
    bought: '2022-04-02',
    daysBetweenUses: 1,
    notes: [
      'A large bamboo cutting board with a juice groove and a handle hole.',
      'It stays on the counter for everyday chopping.',
    ],
    functions: ['holds food for chopping', 'catches juice'],
  },
];

const CATALOG_ITEMS: ApiItem[] = THINGS.map((thing, index) => {
  // A few days apart, the newest first
  const created = NOW - (index * 3 + 1) * DAY - index * HOUR;
  return makeApiItem(thing.name, {
    id: sampleId(1, index + 1),
    creationTime: created,
    lastEditedTime: created,
    notes: thing.notes.map((text) => ({
      text,
      source: 'recognition',
      relatedItemId: null,
      createdAt: created,
    })),
    functions: thing.functions.map((text) => ({ text, source: 'recognition', createdAt: created })),
    colors: thing.colors,
    purchaseDate: thing.bought === null ? -1 : day(thing.bought),
    purchasePrice: thing.price,
    annualUpkeep: thing.upkeep ?? 0,
    daysBetweenUses: thing.daysBetweenUses,
    category: thing.category,
    photoVersion: 'v1',
  });
});

/** The catalog's item by its name, which the sample's other parts name it by. */
const item = (name: string): ApiItem => {
  const found = CATALOG_ITEMS.find((candidate) => candidate.name === name);
  if (!found) throw new Error(`No sample item named ${name}`);
  return found;
};

/** Each item's photo file, by the item's ID. */
export const PHOTO_FILES = new Map(
  THINGS.map((thing, index) => [
    CATALOG_ITEMS[index].id,
    path.join(PHOTOS_DIR, `${thing.photo}.jpg`),
  ]),
);

const usage = (model: string, promptTokens: number, completionTokens: number, costCents: number) =>
  ({
    model,
    promptTokens,
    completionTokens,
    totalTokens: promptTokens + completionTokens,
    costCents,
  }) satisfies Usage;

const CHAT_MODEL = 'openai/gpt-5.6-luna';
const VISION_MODEL = 'google/gemini-3.5-flash-lite';

// The decluttering session on the wok, which saved a note on it.
const WOK = item('Carbon-steel wok');
const WOK_NOTE = 'Last used last spring, for a big stir-fry with friends.';
const WOK_NOTE_TIME = NOW - 6 * 60 * 1000;
WOK.notes.push({
  text: WOK_NOTE,
  source: 'decluttering',
  relatedItemId: null,
  createdAt: WOK_NOTE_TIME,
});
WOK.lastEditedTime = WOK_NOTE_TIME;

export const CATALOG = { items: CATALOG_ITEMS };

/** The item that the desktop catalog's picture opens beside the grid. */
export const OPEN_ITEM_ID = WOK.id;

// --- The assistant ---

const OUTFIT = [
  'Green cable-knit sweater',
  'Blue straight-leg jeans',
  'Beige trench coat',
  'Black Chelsea boots',
  'Navy umbrella',
  'Plaid wool scarf',
].map(item);

export const CONVERSATION: AssistantConversation = {
  messages: [
    {
      id: sampleId(2, 1),
      text: 'What should I wear tomorrow?',
      answer: {
        reply:
          'Tomorrow is cool and wet, 6 to 11 °C with light rain. Wear the sweater and the jeans ' +
          'under the trench coat, with the Chelsea boots. Take the umbrella, and the scarf for ' +
          'the morning.',
        question: null,
        items: OUTFIT.map(({ id, name }) => ({ id, name })),
        sources: [
          {
            chunkId: sampleId(3, 1),
            documentPath: 'dressing-for-the-weather.md',
            title: 'Dressing for the weather',
            sectionPath: 'Rain: an umbrella, a jacket or both',
          },
        ],
        toolCalls: [
          {
            name: 'get_weather',
            arguments: { days: ['2026-11-13'] },
            status: 'ok',
            durationMs: 412,
            summary: 'your location: 6 to 11 °C, light rain',
          },
          {
            name: 'list_catalog',
            arguments: { categories: ['clothing', 'footwear', 'accessories'] },
            status: 'ok',
            durationMs: 96,
            summary: '13 items',
          },
          {
            name: 'search_knowledge_base',
            arguments: { question: 'what to wear in cool weather with light rain' },
            status: 'ok',
            durationMs: 318,
            summary: '5 chunks',
          },
        ],
        needsLocation: false,
        offersDecluttering: false,
        openItemId: null,
        purchase: null,
        usage: usage(CHAT_MODEL, 11840, 412, 0.0587),
      },
    },
  ],
};

// --- Decluttering ---

const SKILLET = item('Cast-iron skillet');
const FRYING_PAN = item('Nonstick frying pan');

export const DECLUTTERING_SESSION: DeclutteringSession = {
  id: sampleId(4, 1),
  createdAt: NOW - 14 * 60 * 1000,
  updatedAt: WOK_NOTE_TIME,
  status: 'open',
  outcome: null,
  target: {
    itemId: WOK.id,
    replacements: [
      {
        itemId: SKILLET.id,
        matches: [
          {
            function: 'sears meat and vegetables',
            replacementFunction: 'sears at high heat',
            similarity: 0.91,
          },
          {
            function: 'stir-fries at high heat',
            replacementFunction: 'sears at high heat',
            similarity: 0.82,
          },
        ],
      },
      {
        itemId: FRYING_PAN.id,
        matches: [
          {
            function: 'stir-fries at high heat',
            replacementFunction: 'cooks with little oil',
            similarity: 0.74,
          },
        ],
      },
    ],
    assessment: {
      verdict: 'confident',
      why:
        'The skillet and the frying pan already sear and stir-fry, and the wok comes off its ' +
        'rail once or twice a year.',
      covered: [
        { function: 'sears meat and vegetables', replacementIds: [SKILLET.id] },
        { function: 'stir-fries at high heat', replacementIds: [SKILLET.id, FRYING_PAN.id] },
      ],
      uncovered: ['deep-fries in less oil'],
      doubt: 'A flat pan holds less food when you toss a big stir-fry.',
    },
  },
  messages: [
    {
      text: 'Start the session.',
      turn: {
        reply:
          'Your carbon-steel wok gets used once or twice a year, and the cast-iron skillet ' +
          'already sears and stir-fries at high heat. The one thing only the wok does is ' +
          'deep-frying in little oil.',
        question: 'When did you last cook something that needed the wok?',
        savedNotes: [],
        trials: [],
      },
      usage: usage(CHAT_MODEL, 4210, 96, 0.0214),
    },
    {
      text: 'Last spring, I think. I made a big stir-fry for friends.',
      turn: {
        reply:
          'A big stir-fry for guests is where its deep bowl helps. In the skillet it takes two ' +
          'batches, a few minutes more. I noted when you last used it.',
        question: 'Would you try two weeks without it, with the skillet instead?',
        savedNotes: [{ itemId: WOK.id, relatedItemId: null, text: WOK_NOTE }],
        trials: [],
      },
      usage: usage(CHAT_MODEL, 4630, 118, 0.0241),
    },
  ],
};

const KETTLE = item('Red stovetop kettle');
const ELECTRIC_KETTLE = item('Electric kettle');

/** A session closed two weeks before, on another item, which the page lists under the open one. */
const KETTLE_SESSION: DeclutteringSessionSummary = {
  id: sampleId(4, 2),
  createdAt: NOW - 15 * DAY,
  updatedAt: NOW - 15 * DAY + 20 * 60 * 1000,
  status: 'closed',
  outcome: 'keep',
  target: {
    itemId: KETTLE.id,
    replacements: [
      {
        itemId: ELECTRIC_KETTLE.id,
        matches: [
          {
            function: 'heats water on a hob',
            replacementFunction: 'boils water fast',
            similarity: 0.86,
          },
        ],
      },
    ],
    assessment: {
      verdict: 'tentative',
      why: 'The electric kettle boils water faster for the same uses.',
      covered: [{ function: 'heats water on a hob', replacementIds: [ELECTRIC_KETTLE.id] }],
      uncovered: ['whistles when ready'],
      doubt: 'It works without power, on a gas hob.',
    },
  },
};

export const DECLUTTERING_SESSIONS: { sessions: DeclutteringSessionSummary[] } = {
  sessions: [
    {
      id: DECLUTTERING_SESSION.id,
      createdAt: DECLUTTERING_SESSION.createdAt,
      updatedAt: DECLUTTERING_SESSION.updatedAt,
      status: DECLUTTERING_SESSION.status,
      outcome: DECLUTTERING_SESSION.outcome,
      target: DECLUTTERING_SESSION.target,
    },
    KETTLE_SESSION,
  ],
};

/** No trial runs: one would stand above the chat on the home page. */
export const TRIALS: TrialList = { trials: [] };

// --- Before you buy ---

const COFFEE_MAKERS = ['French press', 'Moka pot', 'Pour-over dripper'].map(item);

export const BEFORE_YOU_BUY_SESSION: BeforeYouBuySession = {
  id: sampleId(6, 1),
  createdAt: NOW - 9 * 60 * 1000,
  updatedAt: NOW - 4 * 60 * 1000,
  status: 'open',
  outcome: null,
  thing: {
    name: 'Drip coffee maker',
    category: 'kitchen',
    colors: ['black'],
    purchasePrice: 79,
    notes: [
      'A drip coffee maker in black plastic with a glass carafe for ten cups and a warming plate.',
    ],
    functions: ['brews filter coffee for ten', 'keeps coffee warm'],
  },
  thumbnail: `data:image/jpeg;base64,${readFileSync(path.join(PHOTOS_DIR, 'drip-coffee-maker.jpg')).toString('base64')}`,
  messages: [
    {
      text: 'Start the session.',
      turn: {
        reply:
          'You already make coffee three ways: the French press, the moka pot and the pour-over ' +
          'dripper. A drip coffee maker brews the same filter coffee and needs a spot on the ' +
          'counter.',
        question: 'What would it do that the French press does not?',
        itemIds: COFFEE_MAKERS.map(({ id }) => id),
        sources: [],
      },
      usage: usage(CHAT_MODEL, 3920, 88, 0.0198),
    },
    {
      text: 'It makes a whole pot when friends come over.',
      turn: {
        reply:
          'The French press makes four cups at a time, and the moka pot can brew beside it. ' +
          'For a full table that takes a few more minutes, and it costs nothing.',
        question: 'How often do you make coffee for more than four?',
        itemIds: [],
        sources: [],
      },
      usage: usage(CHAT_MODEL, 4310, 74, 0.0207),
    },
  ],
};

// --- The capture ---

/** A box in the capture scene's pixels, 1536 × 1024, as the model's 0 to 1000 scale has it. */
const box = (x0: number, y0: number, x1: number, y1: number): DetectedItem['box_2d'] => [
  Math.round((y0 / 1024) * 1000),
  Math.round((x0 / 1536) * 1000),
  Math.round((y1 / 1024) * 1000),
  Math.round((x1 / 1536) * 1000),
];

const detected = (
  name: string,
  pixels: [number, number, number, number],
  fields: Omit<DetectedItem, 'name' | 'box_2d'>,
): DetectedItem => ({ name, box_2d: box(...pixels), ...fields });

/** The guitar in the capture scene, which looks like the catalog's acoustic guitar. */
export const RECOGNIZED_GUITAR = 'Steel-string acoustic guitar';

export const RECOGNITION: RecognizeResponse = {
  items: [
    detected('Two-person tent', [50, 44, 450, 180], {
      category: 'sports',
      colors: ['green'],
      purchasePrice: 180,
      notes: [
        'A green dome tent packed in its bag with compression straps.',
        'It sleeps two and packs small enough to strap to a backpack.',
      ],
      functions: ['shelters two people', 'packs small'],
    }),
    detected('Orange compression sack', [474, 56, 596, 250], {
      category: 'bags',
      colors: ['orange'],
      purchasePrice: 25,
      notes: ['An orange nylon stuff sack with four compression straps.'],
      functions: ['compresses soft gear'],
    }),
    detected('Blue mummy sleeping bag', [594, 30, 904, 394], {
      category: 'sports',
      colors: ['blue', 'gray'],
      purchasePrice: 120,
      notes: ['A mummy-shaped sleeping bag in blue nylon with a gray lining and a hood.'],
      functions: ['keeps warm at night outdoors'],
    }),
    detected('Foam sleeping pad', [940, 26, 1040, 260], {
      category: 'sports',
      colors: ['gray'],
      purchasePrice: 30,
      notes: ['A rolled closed-cell foam pad tied with two black straps.'],
      functions: ['insulates from the ground'],
    }),
    detected('Camping stove', [1064, 70, 1196, 200], {
      category: 'sports',
      colors: ['silver', 'blue'],
      purchasePrice: 45,
      notes: ['A small burner screwed onto a blue gas canister.'],
      functions: ['boils water outdoors', 'cooks simple meals'],
    }),
    detected('Headlamp', [1230, 80, 1336, 170], {
      category: 'electronics',
      colors: ['black'],
      purchasePrice: 25,
      notes: ['A compact LED headlamp on an elastic band.'],
      functions: ['lights the way hands-free'],
    }),
    detected('Trekking poles', [60, 200, 204, 544], {
      category: 'sports',
      colors: ['black', 'red'],
      purchasePrice: 60,
      notes: ['A pair of adjustable aluminum poles with foam grips and wrist straps.'],
      functions: ['steadies steps on trails'],
    }),
    detected('Binoculars', [190, 216, 370, 410], {
      category: 'hobbies',
      colors: ['black'],
      purchasePrice: 90,
      notes: ['Compact binoculars with a black rubber body and a neck strap.'],
      functions: ['magnifies far things'],
    }),
    detected('Red hiking backpack', [290, 256, 580, 570], {
      category: 'bags',
      colors: ['red', 'gray'],
      purchasePrice: 160,
      notes: ['A 50-liter trekking pack in red nylon with gray straps and a hip belt.'],
      functions: ['carries gear for a few days'],
    }),
    detected('Folding camp chair', [836, 276, 1164, 596], {
      category: 'furniture',
      colors: ['green'],
      purchasePrice: 35,
      notes: ['A folding chair in green polyester on a steel frame, with a cup holder.'],
      functions: ['seats one outdoors', 'folds flat'],
    }),
    detected('Green dry bag', [1144, 236, 1376, 464], {
      category: 'bags',
      colors: ['green'],
      purchasePrice: 25,
      notes: ['A roll-top dry bag in dark green with a shoulder strap.'],
      functions: ['keeps things dry'],
    }),
    detected('Telescopic fishing rod', [1396, 210, 1496, 496], {
      category: 'hobbies',
      colors: ['black'],
      purchasePrice: 55,
      notes: ['A telescopic rod with a spinning reel attached.'],
      functions: ['catches fish'],
    }),
    detected('Blue cooler box', [604, 390, 824, 580], {
      category: 'storage',
      colors: ['blue', 'white'],
      purchasePrice: 40,
      notes: ['A hard cooler box in blue and white plastic with a hinged lid.'],
      functions: ['keeps food cold'],
    }),
    detected('Diamond kite', [1104, 484, 1496, 780], {
      category: 'hobbies',
      colors: ['multicolor'],
      purchasePrice: 20,
      notes: ['A diamond kite in red, yellow, blue and green with a long ribbon tail.'],
      functions: ['flies in the wind'],
    }),
    detected('Wicker picnic basket', [1300, 496, 1520, 690], {
      category: 'storage',
      colors: ['brown'],
      purchasePrice: 45,
      notes: ['A woven wicker basket with a lid and a carrying handle.'],
      functions: ['carries food to a picnic'],
    }),
    detected('White climbing helmet', [86, 536, 226, 680], {
      category: 'sports',
      colors: ['white'],
      purchasePrice: 65,
      notes: ['A light hard-shell helmet in white with vents and an adjustable strap.'],
      functions: ['protects the head'],
    }),
    detected('Orange frisbee', [244, 590, 380, 710], {
      category: 'sports',
      colors: ['orange'],
      purchasePrice: 12,
      notes: ['A plastic flying disc in bright orange.'],
      functions: ['flies for throwing games'],
    }),
    detected('Camera tripod', [416, 600, 536, 870], {
      category: 'hobbies',
      colors: ['black'],
      purchasePrice: 70,
      notes: ['A black aluminum tripod with three-section legs and a ball head.'],
      functions: ['holds a camera steady'],
    }),
    detected('Mirrorless camera', [530, 616, 764, 736], {
      category: 'electronics',
      colors: ['black'],
      purchasePrice: 650,
      notes: ['A black mirrorless camera with a zoom lens and a red and black strap.'],
      functions: ['takes photos'],
    }),
    detected(RECOGNIZED_GUITAR, [632, 586, 990, 980], {
      category: 'hobbies',
      colors: ['beige'],
      purchasePrice: 399,
      notes: ['A full-size acoustic guitar with a natural spruce top and a black pickguard.'],
      functions: ['plays chords and songs'],
    }),
    detected('Badminton rackets', [50, 690, 356, 950], {
      category: 'sports',
      colors: ['blue', 'red'],
      purchasePrice: 30,
      notes: ['Two badminton rackets, one red and one blue, with a white shuttlecock.'],
      functions: ['plays badminton'],
    }),
    detected('Black skateboard', [948, 700, 1236, 970], {
      category: 'sports',
      colors: ['black'],
      purchasePrice: 70,
      notes: ['A skateboard with a black grip-tape deck and cream wheels.'],
      functions: ['rides on smooth paths'],
    }),
    detected('Inline skates', [1204, 736, 1504, 924], {
      category: 'sports',
      colors: ['gray', 'black'],
      purchasePrice: 110,
      notes: ['A pair of inline skates in gray and black with buckled cuffs.'],
      functions: ['skates on smooth paths'],
    }),
  ],
  usage: usage(VISION_MODEL, 2310, 1890, 0.0912),
  privacyUsage: usage(VISION_MODEL, 1300, 40, 0.009),
};

/** The stored items that each recognized item may duplicate, by its name. */
export const DUPLICATES = new Map([[RECOGNIZED_GUITAR, [item('Acoustic guitar').id]]]);
