// One-off export of golden recognition fixtures for the backend's parity tests.
// It runs the TypeScript recognition code through Vite's SSR loader and writes
// ../backend/tests/fixtures/golden/. The last Stage 1 commit deletes this script together
// with that code, and the fixtures stay.
//
// Run in frontend/: node scripts/exportRecognitionGolden.mjs

import { mkdir, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';

const FRONTEND_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const OUTPUT_DIR = path.resolve(FRONTEND_DIR, '../backend/tests/fixtures/golden');
const SERVICES_DIR = '/src/features/capture/services';

const DUMMY_API_KEY = 'golden-dummy-key';
const API_KEY_PLACEHOLDER = '<api key>';
const IMAGE_URL_PLACEHOLDER = '<image data URL>';
// A 1×1 PNG. The fixtures record it only as the placeholder.
const TINY_PNG_DATA_URL =
  'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==';

const baseItem = () => ({
  box_2d: [120, 80, 640, 410],
  name: 'Canvas tote bag',
  description: 'A beige canvas tote bag with two long shoulder straps.',
  longDescription:
    'A sturdy beige canvas tote bag with two long shoulder straps and an open top. The fabric shows light creasing near the handles. It carries groceries, library books and everyday errands.',
  category: 'bags',
  tags: ['tote', 'shopping'],
  color: 'beige',
  material: 'canvas',
  weight: 0.3,
  size: 'M',
  purchasePrice: 25,
  volume_estimate: {
    dimensions_cm: { width: 40, height: 42, depth: 10 },
    compressibility: 'high',
    confidence: 0.7,
  },
  orientation: 'vertical',
});

const secondItem = () => ({
  box_2d: [700, 520, 910, 780],
  name: 'Ceramic coffee mug',
  description: 'A white ceramic coffee mug with a rounded handle.',
  longDescription:
    'A white ceramic coffee mug with a glossy glaze and a rounded handle. A small chip marks the rim. It is used for coffee, tea and other hot drinks.',
  category: 'kitchen',
  tags: ['mug', 'coffee', 'tableware'],
  color: 'white',
  material: 'ceramic',
  weight: 0.35,
  size: 'S',
  purchasePrice: 12,
  volume_estimate: {
    dimensions_cm: { width: 12, height: 10, depth: 9 },
    compressibility: 'none',
    confidence: 0.9,
  },
  orientation: 'neutral',
});

const response = (items, safetyBlock = null) => ({ items, safetyBlock });
const withItem = (changes) => response([{ ...baseItem(), ...changes }]);
const withVolume = (changes) =>
  withItem({ volume_estimate: { ...baseItem().volume_estimate, ...changes } });
const withDimensions = (changes) =>
  withVolume({ dimensions_cm: { ...baseItem().volume_estimate.dimensions_cm, ...changes } });
const withoutField = (field) => {
  const item = baseItem();
  delete item[field];
  return response([item]);
};
const withoutVolumeField = (field) => {
  const volume = { ...baseItem().volume_estimate };
  delete volume[field];
  return withItem({ volume_estimate: volume });
};
const repeatItems = (count) => response(Array.from({ length: count }, () => baseItem()));
const eachValue = (field, values) =>
  response(values.map((value) => ({ ...baseItem(), [field]: value })));
// Raw JSON text for values a JSON value cannot hold, such as 1e400.
const itemText = (search, replacement) => {
  const text = JSON.stringify(withItem({}));
  if (!text.includes(search)) throw new Error(`Search text not found: ${search}`);
  return text.replace(search, replacement);
};

const CATEGORY_KEYS = [
  'accessories',
  'bags',
  'cable',
  'care',
  'cleaning',
  'clothing',
  'electronics',
  'footwear',
  'furniture',
  'hobbies',
  'home',
  'kitchen',
  'mobility',
  'paper',
  'pets',
  'sports',
  'storage',
  'textiles',
  'tools',
  'other',
];
const MATERIALS = [
  'plastic',
  'metal',
  'glass',
  'wood',
  'ceramic',
  'paper',
  'rubber',
  'leather',
  'cotton',
  'wool',
  'canvas',
  'synthetic',
  'mixed',
];
const ORIENTATIONS = ['horizontal', 'vertical', 'diagonal-forward', 'diagonal-backward', 'neutral'];

// A case with `value` passes the value to parseRecognitionResponse(). A case with `text`
// passes the text to JSON.parse() first.
const VALIDATION_CASES = [
  { name: 'valid_single_item', value: withItem({}) },
  { name: 'valid_two_items', value: response([baseItem(), secondItem()]) },
  { name: 'valid_empty_items', value: response([]) },
  { name: 'extra_fields_are_dropped', value: { ...withItem({ brand: 'Acme' }), note: 'extra' } },

  { name: 'box_reversed_corners', value: withItem({ box_2d: [640, 410, 120, 80] }) },
  { name: 'box_reversed_y_only', value: withItem({ box_2d: [640, 80, 120, 410] }) },
  { name: 'box_reversed_x_only', value: withItem({ box_2d: [120, 410, 640, 80] }) },
  { name: 'box_fractional', value: withItem({ box_2d: [120.5, 80.25, 640.75, 410.125] }) },
  { name: 'box_full_range', value: withItem({ box_2d: [0, 0, 1000, 1000] }) },
  { name: 'box_zero_height', value: withItem({ box_2d: [300, 100, 300, 500] }) },
  { name: 'box_zero_width', value: withItem({ box_2d: [100, 500, 600, 500] }) },
  { name: 'box_exactly_8_units', value: withItem({ box_2d: [100, 100, 108, 108] }) },
  { name: 'box_height_below_8_units', value: withItem({ box_2d: [100, 100, 107.9, 500] }) },
  { name: 'box_width_below_8_units', value: withItem({ box_2d: [100, 100, 500, 107] }) },
  { name: 'box_below_zero', value: withItem({ box_2d: [-1, 80, 640, 410] }) },
  { name: 'box_above_1000', value: withItem({ box_2d: [120, 80, 1000.5, 410] }) },
  { name: 'box_three_values', value: withItem({ box_2d: [120, 80, 640] }) },
  { name: 'box_five_values', value: withItem({ box_2d: [120, 80, 640, 410, 5] }) },
  { name: 'box_not_an_array', value: withItem({ box_2d: '120,80,640,410' }) },
  { name: 'box_string_coordinate', value: withItem({ box_2d: ['120', 80, 640, 410] }) },
  { name: 'box_null_coordinate', value: withItem({ box_2d: [null, 80, 640, 410] }) },
  { name: 'box_boolean_coordinate', value: withItem({ box_2d: [true, 80, 640, 410] }) },
  { name: 'box_missing', value: withoutField('box_2d') },
  {
    name: 'box_infinite_coordinate',
    text: itemText('[120,80,640,410]', '[120,80,1e400,410]'),
  },
  {
    name: 'box_huge_integer_coordinate',
    text: itemText('[120,80,640,410]', `[120,80,1${'0'.repeat(400)},410]`),
  },

  { name: 'name_whitespace_collapsed', value: withItem({ name: '  Canvas \n\t tote   bag  ' }) },
  {
    name: 'name_unicode_whitespace_collapsed',
    value: withItem({ name: '\u00a0Canvas\u2003tote\u2028bag\u3000\ufeff' }),
  },
  {
    name: 'name_control_separators_kept',
    value: withItem({ name: 'Canvas\u001ctote\u0085bag\u180ebox' }),
  },
  { name: 'name_only_whitespace', value: withItem({ name: ' \n\t ' }) },
  { name: 'name_empty', value: withItem({ name: '' }) },
  { name: 'name_not_a_string', value: withItem({ name: 42 }) },
  { name: 'name_missing', value: withoutField('name') },
  { name: 'name_at_limit', value: withItem({ name: 'n'.repeat(120) }) },
  { name: 'name_over_limit', value: withItem({ name: 'n'.repeat(121) }) },
  {
    name: 'name_limit_after_collapsing',
    value: withItem({ name: `${'a'.repeat(60)}          ${'b'.repeat(59)}` }),
  },
  { name: 'name_limit_counts_utf16_units', value: withItem({ name: '\u{1f4e6}'.repeat(60) }) },
  {
    name: 'name_limit_counts_utf16_units_over',
    value: withItem({ name: '\u{1f4e6}'.repeat(61) }),
  },
  {
    name: 'name_lone_surrogate',
    text: itemText('"name":"Canvas tote bag"', '"name":"Canvas \\ud800 bag"'),
  },
  { name: 'description_at_limit', value: withItem({ description: 'd'.repeat(320) }) },
  { name: 'description_over_limit', value: withItem({ description: 'd'.repeat(321) }) },
  { name: 'description_missing', value: withoutField('description') },
  { name: 'long_description_at_limit', value: withItem({ longDescription: 'l'.repeat(1200) }) },
  { name: 'long_description_over_limit', value: withItem({ longDescription: 'l'.repeat(1201) }) },
  { name: 'long_description_missing', value: withoutField('longDescription') },

  { name: 'tags_lowercased', value: withItem({ tags: ['Tote', 'SHOPPING'] }) },
  {
    name: 'tags_non_ascii_lowercased',
    value: withItem({ tags: ['ÉCOLE', 'Straße', 'ΟΔΟΣ', 'İSTANBUL'] }),
  },
  {
    name: 'tags_whitespace_collapsed',
    value: withItem({ tags: ['  travel \n bag ', 'carry-on'] }),
  },
  { name: 'tags_deduplicated_after_counting', value: withItem({ tags: ['tote', 'Tote'] }) },
  { name: 'tags_five_with_duplicates', value: withItem({ tags: ['a', 'A', 'b', 'B', 'c'] }) },
  { name: 'tags_five', value: withItem({ tags: ['a', 'b', 'c', 'd', 'e'] }) },
  { name: 'tags_one', value: withItem({ tags: ['tote'] }) },
  { name: 'tags_six', value: withItem({ tags: ['a', 'b', 'c', 'd', 'e', 'f'] }) },
  { name: 'tags_empty', value: withItem({ tags: [] }) },
  { name: 'tags_not_an_array', value: withItem({ tags: 'tote, shopping' }) },
  { name: 'tags_missing', value: withoutField('tags') },
  { name: 'tag_empty', value: withItem({ tags: ['', 'tote'] }) },
  { name: 'tag_not_a_string', value: withItem({ tags: [1, 'tote'] }) },
  { name: 'tag_at_limit', value: withItem({ tags: ['t'.repeat(32), 'tote'] }) },
  { name: 'tag_over_limit', value: withItem({ tags: ['t'.repeat(33), 'tote'] }) },
  { name: 'tag_checked_before_count', value: withItem({ tags: [7] }) },

  { name: 'weight_zero', value: withItem({ weight: 0 }) },
  { name: 'weight_at_limit', value: withItem({ weight: 500 }) },
  { name: 'weight_over_limit', value: withItem({ weight: 500.01 }) },
  { name: 'weight_negative', value: withItem({ weight: -0.1 }) },
  { name: 'weight_string', value: withItem({ weight: '0.3' }) },
  { name: 'weight_boolean', value: withItem({ weight: true }) },
  { name: 'weight_null', value: withItem({ weight: null }) },
  { name: 'weight_missing', value: withoutField('weight') },
  { name: 'weight_infinite', text: itemText('"weight":0.3', '"weight":-1e400') },
  { name: 'purchase_price_zero', value: withItem({ purchasePrice: 0 }) },
  { name: 'purchase_price_at_limit', value: withItem({ purchasePrice: 100000 }) },
  {
    name: 'purchase_price_exponent_notation',
    text: itemText('"purchasePrice":25', '"purchasePrice":1E5'),
  },
  { name: 'purchase_price_over_limit', value: withItem({ purchasePrice: 100000.01 }) },
  { name: 'purchase_price_negative', value: withItem({ purchasePrice: -1 }) },
  { name: 'purchase_price_missing', value: withoutField('purchasePrice') },

  { name: 'volume_zero_dimensions', value: withDimensions({ width: 0, height: 0, depth: 0 }) },
  {
    name: 'volume_dimensions_at_limit',
    value: withDimensions({ width: 500, height: 500, depth: 500 }),
  },
  { name: 'volume_width_over_limit', value: withDimensions({ width: 500.5 }) },
  { name: 'volume_height_negative', value: withDimensions({ height: -1 }) },
  { name: 'volume_depth_string', value: withDimensions({ depth: '10' }) },
  { name: 'volume_depth_boolean', value: withDimensions({ depth: true }) },
  { name: 'volume_width_infinite', text: itemText('"width":40', '"width":1e400') },
  {
    name: 'volume_dimension_missing',
    value: withVolume({ dimensions_cm: { width: 40, height: 42 } }),
  },
  { name: 'volume_dimensions_not_an_object', value: withVolume({ dimensions_cm: [40, 42, 10] }) },
  { name: 'volume_dimensions_missing', value: withoutVolumeField('dimensions_cm') },
  { name: 'volume_not_an_object', value: withItem({ volume_estimate: 'large' }) },
  { name: 'volume_array', value: withItem({ volume_estimate: [] }) },
  { name: 'volume_missing', value: withoutField('volume_estimate') },
  {
    name: 'volume_camel_case_key_ignored',
    value: withItem({ volume_estimate: undefined, volumeEstimate: baseItem().volume_estimate }),
  },
  { name: 'volume_compressibility_medium', value: withVolume({ compressibility: 'medium' }) },
  { name: 'volume_compressibility_none', value: withVolume({ compressibility: 'none' }) },
  { name: 'volume_compressibility_invalid', value: withVolume({ compressibility: 'low' }) },
  { name: 'volume_compressibility_uppercase', value: withVolume({ compressibility: 'High' }) },
  { name: 'volume_compressibility_array', value: withVolume({ compressibility: ['high'] }) },
  { name: 'volume_compressibility_missing', value: withoutVolumeField('compressibility') },
  { name: 'volume_confidence_zero', value: withVolume({ confidence: 0 }) },
  { name: 'volume_confidence_one', value: withVolume({ confidence: 1 }) },
  { name: 'volume_confidence_over_one', value: withVolume({ confidence: 1.01 }) },
  { name: 'volume_confidence_negative', value: withVolume({ confidence: -0.1 }) },
  { name: 'volume_confidence_string', value: withVolume({ confidence: '0.7' }) },
  { name: 'volume_confidence_boolean', value: withVolume({ confidence: true }) },
  { name: 'volume_confidence_missing', value: withoutVolumeField('confidence') },

  { name: 'category_each_key_kept', value: eachValue('category', CATEGORY_KEYS) },
  { name: 'category_unknown_becomes_other', value: withItem({ category: 'gadgets' }) },
  { name: 'category_label_becomes_other', value: withItem({ category: 'Bags & Luggage' }) },
  { name: 'category_uppercase_becomes_other', value: withItem({ category: 'BAGS' }) },
  { name: 'category_number_becomes_other', value: withItem({ category: 5 }) },
  { name: 'category_array_becomes_other', value: withItem({ category: ['bags'] }) },
  { name: 'category_missing_becomes_other', value: withoutField('category') },
  { name: 'size_each_value_kept', value: eachValue('size', ['XS', 'S', 'M', 'L', 'XL']) },
  { name: 'size_invalid', value: withItem({ size: 'XXL' }) },
  { name: 'size_lowercase', value: withItem({ size: 'm' }) },
  { name: 'size_array', value: withItem({ size: ['M'] }) },
  { name: 'size_missing', value: withoutField('size') },
  { name: 'color_multi_word', value: withItem({ color: 'rose gold' }) },
  { name: 'color_invalid', value: withItem({ color: 'teal' }) },
  { name: 'color_uppercase', value: withItem({ color: 'Beige' }) },
  { name: 'color_object', value: withItem({ color: {} }) },
  { name: 'color_missing', value: withoutField('color') },
  { name: 'material_each_value_kept', value: eachValue('material', MATERIALS) },
  { name: 'material_invalid', value: withItem({ material: 'bamboo' }) },
  { name: 'material_missing', value: withoutField('material') },
  { name: 'orientation_each_value_kept', value: eachValue('orientation', ORIENTATIONS) },
  { name: 'orientation_invalid', value: withItem({ orientation: 'upside-down' }) },
  { name: 'orientation_missing', value: withoutField('orientation') },

  { name: 'size_checked_before_box', value: withItem({ size: 'XXL', box_2d: [0, 0, 1, 1] }) },
  { name: 'size_checked_before_color', value: withItem({ size: 'XXL', color: 'teal' }) },
  { name: 'color_checked_before_material', value: withItem({ color: 'teal', material: 'bamboo' }) },
  {
    name: 'material_checked_before_orientation',
    value: withItem({ material: 'bamboo', orientation: 'upside-down' }),
  },
  {
    name: 'orientation_checked_before_name',
    value: withItem({ orientation: 'upside-down', name: '' }),
  },
  { name: 'box_checked_before_name', value: withItem({ box_2d: [0, 0, 1, 1], name: '' }) },
  { name: 'name_checked_before_description', value: withItem({ name: '', description: '' }) },
  {
    name: 'description_checked_before_long_description',
    value: withItem({ description: '', longDescription: '' }),
  },
  {
    name: 'long_description_checked_before_tags',
    value: withItem({ longDescription: '', tags: [] }),
  },
  { name: 'tags_checked_before_weight', value: withItem({ tags: [], weight: -1 }) },
  { name: 'weight_checked_before_price', value: withItem({ weight: -1, purchasePrice: -1 }) },
  {
    name: 'price_checked_before_volume',
    value: withItem({ purchasePrice: -1, volume_estimate: null }),
  },

  { name: 'items_at_limit', value: repeatItems(24) },
  { name: 'items_over_limit', value: repeatItems(25) },
  {
    name: 'items_over_limit_checked_first',
    value: response(Array.from({ length: 25 }, () => 'not an item')),
  },
  {
    name: 'one_invalid_item_fails_all',
    value: response([baseItem(), { ...secondItem(), color: 'teal' }]),
  },
  { name: 'item_null', value: response([null]) },
  { name: 'item_string', value: response(['tote bag']) },
  { name: 'item_array', value: response([[baseItem()]]) },
  { name: 'items_missing', value: { safetyBlock: null } },
  { name: 'items_not_an_array', value: { items: {}, safetyBlock: null } },
  { name: 'items_null', value: { items: null, safetyBlock: null } },
  { name: 'response_array', value: [] },
  { name: 'response_null', value: null },
  { name: 'response_string', value: 'items' },
  { name: 'response_number', value: 42 },

  { name: 'safety_block_missing', value: { items: [baseItem()] } },
  { name: 'safety_block_null', value: response([baseItem()], null) },
  {
    name: 'safety_block_sensitive_content',
    value: response([], {
      reason: 'sensitive_content',
      message:
        'This photo includes sensitive content or personal information. Use a photo that only shows belongings.',
    }),
  },
  {
    name: 'safety_block_low_confidence',
    value: response([], {
      reason: 'low_confidence',
      message:
        'This photo is too unclear to analyze safely. Retake it with the items fully visible.',
    }),
  },
  {
    name: 'safety_block_unsupported_content',
    value: response([], { reason: 'unsupported_content', message: 'No belongings found.' }),
  },
  { name: 'safety_block_without_message', value: response([], { reason: 'low_confidence' }) },
  {
    name: 'safety_block_non_string_message',
    value: response([], { reason: 'low_confidence', message: 42 }),
  },
  {
    name: 'safety_block_empty_message',
    value: response([], { reason: 'low_confidence', message: '' }),
  },
  {
    name: 'safety_block_extra_field',
    value: response([], { reason: 'low_confidence', message: 'Too dark.', detail: 'extra' }),
  },
  {
    name: 'safety_block_with_items',
    value: response([baseItem()], { reason: 'sensitive_content', message: 'Blocked.' }),
  },
  {
    name: 'safety_block_with_invalid_items',
    value: response([{ ...baseItem(), color: 'teal' }], {
      reason: 'sensitive_content',
      message: 'Blocked.',
    }),
  },
  {
    name: 'safety_block_checked_before_items',
    value: response([{ ...baseItem(), color: 'teal' }], { reason: 'bogus' }),
  },
  {
    name: 'safety_block_invalid_reason',
    value: response([], { reason: 'violence', message: 'Blocked.' }),
  },
  { name: 'safety_block_reason_array', value: response([], { reason: ['low_confidence'] }) },
  { name: 'safety_block_missing_reason', value: response([], { message: 'Blocked.' }) },
  { name: 'safety_block_string', value: response([], 'sensitive_content') },
  { name: 'safety_block_array', value: response([], []) },
  { name: 'safety_block_false', value: response([], false) },
  { name: 'safety_block_zero', value: response([], 0) },
  { name: 'safety_block_empty_string', value: response([], '') },

  {
    name: 'json_duplicate_keys_keep_the_last',
    text: `{"items":[],"items":[${JSON.stringify(baseItem())}],"safetyBlock":null}`,
  },
  { name: 'json_nan_literal', text: '{"items":[],"safetyBlock":NaN}' },
  { name: 'json_infinity_literal', text: '{"items":[],"safetyBlock":null,"x":Infinity}' },
  { name: 'json_negative_infinity_literal', text: '{"items":[],"safetyBlock":null,"x":-Infinity}' },
  { name: 'json_trailing_comma', text: '{"items":[],"safetyBlock":null,}' },
  { name: 'json_single_quotes', text: "{'items':[],'safetyBlock':null}" },
  { name: 'json_trailing_text', text: '{"items":[],"safetyBlock":null}\nHope this helps!' },
];

const VALID_CONTENT = JSON.stringify(withItem({}));
const USAGE = { prompt_tokens: 1850, completion_tokens: 420, total_tokens: 2270, cost: 0.000321 };

const chatResult = ({
  content,
  finishReason = 'stop',
  refusal = null,
  usage = USAGE,
  choices,
} = {}) => ({
  id: 'gen-golden-0001',
  object: 'chat.completion',
  created: 1790000000,
  model: 'google/gemini-3.5-flash-lite',
  system_fingerprint: null,
  choices: choices ?? [
    { index: 0, finish_reason: finishReason, message: { role: 'assistant', content, refusal } },
  ],
  ...(usage === null ? {} : { usage }),
});

const jsonResponse = (body, status = 200) => ({
  status,
  headers: { 'content-type': 'application/json' },
  body,
});
const textResponse = (bodyText, contentType, status = 200) => ({
  status,
  headers: { 'content-type': contentType },
  body_text: bodyText,
});
const errorBody = (code, message) => ({ error: { code, message } });

const OK = { status: 200 };
const billedError = (status, code) => ({ status, code, billed: true });
const unbilledError = (status, code) => ({ status, code, billed: false });
const INVALID_OUTPUT = billedError(502, 'invalid_model_output');
const PROVIDER_ERROR = unbilledError(502, 'provider_error');

// `backend` is written by hand from the error table in the Stage 1 plan. It is not exported.
const SERVICE_CASES = [
  { name: 'success', response: jsonResponse(chatResult({ content: VALID_CONTENT })), backend: OK },
  {
    name: 'success_json_fence',
    response: jsonResponse(chatResult({ content: `\`\`\`json\n${VALID_CONTENT}\n\`\`\`` })),
    backend: OK,
  },
  {
    name: 'success_bare_fence',
    response: jsonResponse(chatResult({ content: `\`\`\`\n${VALID_CONTENT}\n\`\`\`` })),
    backend: OK,
  },
  {
    name: 'success_fence_marker_inside_a_string',
    response: jsonResponse(
      chatResult({ content: JSON.stringify(withItem({ name: 'Canvas ```json tote bag' })) }),
    ),
    backend: OK,
  },
  {
    name: 'success_surrounding_bom_and_unicode_whitespace',
    response: jsonResponse(chatResult({ content: `\ufeff \n${VALID_CONTENT}\n\u00a0\u3000` })),
    backend: OK,
  },
  {
    name: 'success_content_parts',
    response: jsonResponse(
      chatResult({
        content: [
          { type: 'text', text: VALID_CONTENT.slice(0, 100) },
          { type: 'text', text: VALID_CONTENT.slice(100) },
        ],
      }),
    ),
    backend: OK,
  },
  {
    name: 'success_content_parts_skip_non_text',
    response: jsonResponse(
      chatResult({
        content: [
          { type: 'text', text: VALID_CONTENT },
          { type: 'image_url', image_url: { url: 'https://example.com/photo.png' } },
        ],
      }),
    ),
    backend: OK,
  },
  {
    name: 'success_empty_refusal',
    response: jsonResponse(chatResult({ content: VALID_CONTENT, refusal: '' })),
    backend: OK,
  },
  {
    name: 'success_without_usage',
    response: jsonResponse(chatResult({ content: VALID_CONTENT, usage: null })),
    backend: { status: 200, usage: null },
  },
  {
    name: 'success_null_cost',
    response: jsonResponse(chatResult({ content: VALID_CONTENT, usage: { ...USAGE, cost: null } })),
    backend: OK,
  },
  ...[2.5e-8, 5e-9, 1.25e-8, 1.5e-9, 0.123456789, 0.0012345675, 1.00000005].map((cost) => ({
    name: `cost_rounding_${String(cost).replace(/[.-]/g, '_')}`,
    response: jsonResponse(chatResult({ content: VALID_CONTENT, usage: { ...USAGE, cost } })),
    backend: OK,
  })),

  {
    name: 'refusal',
    response: jsonResponse(
      chatResult({ content: null, refusal: 'I cannot help with that request.' }),
    ),
    backend: billedError(422, 'sensitive_content'),
  },
  {
    name: 'finish_reason_content_filter',
    response: jsonResponse(chatResult({ content: null, finishReason: 'content_filter' })),
    backend: billedError(422, 'sensitive_content'),
  },
  {
    name: 'finish_reason_content_filter_with_valid_content',
    response: jsonResponse(chatResult({ content: VALID_CONTENT, finishReason: 'content_filter' })),
    backend: billedError(422, 'sensitive_content'),
  },
  {
    name: 'finish_reason_length_with_truncated_output',
    response: jsonResponse(
      chatResult({ content: VALID_CONTENT.slice(0, 200), finishReason: 'length' }),
    ),
    backend: INVALID_OUTPUT,
  },

  {
    name: 'safety_block_sensitive_content',
    response: jsonResponse(
      chatResult({
        content: JSON.stringify(
          response([], { reason: 'sensitive_content', message: 'Sensitive photo.' }),
        ),
      }),
    ),
    backend: billedError(422, 'sensitive_content'),
  },
  {
    name: 'safety_block_low_confidence',
    response: jsonResponse(
      chatResult({
        content: JSON.stringify(response([], { reason: 'low_confidence', message: 'Too dark.' })),
      }),
    ),
    backend: billedError(422, 'low_confidence'),
  },
  {
    name: 'safety_block_unsupported_content',
    response: jsonResponse(
      chatResult({
        content: JSON.stringify(
          response([], { reason: 'unsupported_content', message: 'No belongings found.' }),
        ),
      }),
    ),
    backend: billedError(422, 'unsupported_content'),
  },
  {
    name: 'safety_block_with_items',
    response: jsonResponse(
      chatResult({
        content: JSON.stringify(
          response([baseItem()], { reason: 'sensitive_content', message: 'Blocked.' }),
        ),
      }),
    ),
    backend: billedError(422, 'sensitive_content'),
  },
  {
    name: 'safety_block_invalid_reason',
    response: jsonResponse(
      chatResult({
        content: JSON.stringify(response([], { reason: 'violence', message: 'Blocked.' })),
      }),
    ),
    backend: INVALID_OUTPUT,
  },

  {
    name: 'empty_content',
    response: jsonResponse(chatResult({ content: '' })),
    backend: INVALID_OUTPUT,
  },
  {
    name: 'whitespace_content',
    response: jsonResponse(chatResult({ content: ' \n\t\u00a0' })),
    backend: INVALID_OUTPUT,
  },
  {
    name: 'null_content',
    response: jsonResponse(chatResult({ content: null })),
    backend: INVALID_OUTPUT,
  },
  { name: 'missing_content', response: jsonResponse(chatResult({})), backend: INVALID_OUTPUT },
  {
    name: 'fences_only',
    response: jsonResponse(chatResult({ content: '```json\n```' })),
    backend: INVALID_OUTPUT,
  },
  {
    name: 'not_json',
    response: jsonResponse(chatResult({ content: 'I found a canvas tote bag.' })),
    backend: INVALID_OUTPUT,
  },
  {
    name: 'json_failing_validation',
    response: jsonResponse(chatResult({ content: JSON.stringify(withItem({ color: 'teal' })) })),
    backend: INVALID_OUTPUT,
  },
  {
    name: 'json_array',
    response: jsonResponse(chatResult({ content: '[]' })),
    backend: INVALID_OUTPUT,
  },

  {
    name: 'no_choices',
    response: jsonResponse(chatResult({ choices: [] })),
    backend: billedError(502, 'provider_error'),
  },
  {
    name: 'http_400',
    response: jsonResponse(errorBody(400, 'Provider returned error'), 400),
    backend: PROVIDER_ERROR,
  },
  {
    name: 'http_401',
    response: jsonResponse(errorBody(401, 'No cookie auth credentials found'), 401),
    backend: PROVIDER_ERROR,
  },
  {
    name: 'http_402',
    response: jsonResponse(errorBody(402, 'Insufficient credits'), 402),
    backend: PROVIDER_ERROR,
  },
  {
    name: 'http_429',
    response: jsonResponse(errorBody(429, 'Rate limit exceeded'), 429),
    backend: PROVIDER_ERROR,
  },
  {
    name: 'http_200_truncated_json_body',
    response: textResponse('{"id":"gen-golden-0001","choices":[', 'application/json'),
    backend: PROVIDER_ERROR,
  },
  {
    name: 'http_200_html_body',
    response: textResponse('<html><body>Bad gateway</body></html>', 'text/html'),
    backend: PROVIDER_ERROR,
  },
];

class MemoryStorage {
  #values = new Map();
  get length() {
    return this.#values.size;
  }
  key(index) {
    return [...this.#values.keys()][index] ?? null;
  }
  getItem(key) {
    return this.#values.get(key) ?? null;
  }
  setItem(key, value) {
    this.#values.set(key, String(value));
  }
  removeItem(key) {
    this.#values.delete(key);
  }
  clear() {
    this.#values.clear();
  }
}

const roundTrip = (value) => JSON.parse(JSON.stringify(value));

// Like JSON.stringify(value, null, 2), but an array or object that fits in 80 characters stays
// on one line, which keeps the fixtures easy to scan.
const formatJson = (value, indent = '') => {
  const compact = JSON.stringify(value);
  if (typeof value !== 'object' || value === null || compact.length <= 80) return compact;
  const inner = `${indent}  `;
  const lines = Array.isArray(value)
    ? value.map((entry) => inner + formatJson(entry, inner))
    : Object.entries(value).map(
        ([key, entry]) => `${inner}${JSON.stringify(key)}: ${formatJson(entry, inner)}`,
      );
  const [open, close] = Array.isArray(value) ? ['[', ']'] : ['{', '}'];
  return `${open}\n${lines.join(',\n')}\n${indent}${close}`;
};

// Escapes every character outside printable ASCII, so invisible ones such as U+FEFF show up in
// the fixtures. JSON syntax is ASCII, so this changes only how strings are spelled.
const escapeNonAscii = (text) =>
  text.replace(/[^\n -~]/g, (char) => `\\u${char.charCodeAt(0).toString(16).padStart(4, '0')}`);

const writeJson = (fileName, data) =>
  writeFile(
    path.join(OUTPUT_DIR, fileName),
    `${escapeNonAscii(formatJson(roundTrip(data)))}\n`,
    'utf8',
  );

const replaceString = (value, search, replacement, counter) => {
  if (value === search) {
    counter.count += 1;
    return replacement;
  }
  if (Array.isArray(value)) {
    return value.map((entry) => replaceString(entry, search, replacement, counter));
  }
  if (typeof value === 'object' && value !== null) {
    return Object.fromEntries(
      Object.entries(value).map(([key, entry]) => [
        key,
        replaceString(entry, search, replacement, counter),
      ]),
    );
  }
  return value;
};

const QUIET_CONSOLE_METHODS = [
  'log',
  'info',
  'warn',
  'error',
  'debug',
  'group',
  'groupEnd',
  'table',
];

// analyzeImage() logs parse errors and a table of detected items, and Dexie fails to store the
// request because Node has no IndexedDB. None of that belongs in the export's output.
const quietly = async (run) => {
  const saved = QUIET_CONSOLE_METHODS.map((method) => [method, console[method]]);
  for (const method of QUIET_CONSOLE_METHODS) console[method] = () => {};
  try {
    return await run();
  } finally {
    for (const [method, original] of saved) console[method] = original;
  }
};

const runValidationCase = (parseRecognitionResponse, testCase) => {
  let input = testCase.input;
  if ('text' in testCase) {
    try {
      input = JSON.parse(testCase.text);
    } catch {
      return { ok: false, stage: 'json' };
    }
  }
  try {
    return { ok: true, result: roundTrip(parseRecognitionResponse(input)) };
  } catch (error) {
    return { ok: false, stage: 'validation', error: error.message };
  }
};

const main = async () => {
  // Node's own localStorage does not work without --localstorage-file, and the persisted
  // settings store needs one.
  Object.defineProperty(globalThis, 'localStorage', {
    value: new MemoryStorage(),
    configurable: true,
  });

  const requests = [];
  let cannedResponse;
  // The SDK calls the global fetch at request time.
  globalThis.fetch = async (input, init) => {
    const request = new Request(input, init);
    requests.push({
      method: request.method,
      url: request.url,
      headers: Object.fromEntries(request.headers),
      body: await request.text(),
    });
    const { status, headers, body, body_text: bodyText } = cannedResponse;
    return new Response(bodyText ?? JSON.stringify(body), { status, headers });
  };

  const server = await createServer({
    root: FRONTEND_DIR,
    logLevel: 'error',
    appType: 'custom',
    server: { middlewareMode: true, hmr: false, ws: false },
  });

  try {
    const load = (modulePath) => server.ssrLoadModule(modulePath);
    const { useUserStore } = await load('/src/store.ts');
    const aiModels = await load('/src/aiModels.ts');
    const { buildRecognitionPrompt } = await load(`${SERVICES_DIR}/recognition/prompt.ts`);
    const { RECOGNITION_RESPONSE_JSON_SCHEMA } = await load(
      `${SERVICES_DIR}/recognition/schema.ts`,
    );
    const { parseRecognitionResponse } = await load(`${SERVICES_DIR}/recognition/validation.ts`);
    const { analyzeImage } = await load(`${SERVICES_DIR}/openRouter.ts`);

    useUserStore.setState({
      openRouterApiKey: DUMMY_API_KEY,
      recognitionModel: aiModels.DEFAULT_RECOGNITION_MODEL,
    });

    const validationCases = VALIDATION_CASES.map((testCase) => {
      const fixtureCase =
        'text' in testCase
          ? { name: testCase.name, text: testCase.text }
          : { name: testCase.name, input: roundTrip(testCase.value) };
      return { ...fixtureCase, expected: runValidationCase(parseRecognitionResponse, fixtureCase) };
    });

    const serviceCases = [];
    for (const testCase of SERVICE_CASES) {
      cannedResponse = testCase.response;
      const requestCount = requests.length;
      const typescript = await quietly(async () => {
        try {
          return { ok: true, result: roundTrip(await analyzeImage(TINY_PNG_DATA_URL)) };
        } catch (error) {
          return { ok: false, error: error.message };
        }
      });
      serviceCases.push({
        name: testCase.name,
        response: testCase.response,
        typescript,
        fetch_calls: requests.length - requestCount,
        backend: testCase.backend,
      });
    }

    const [firstRequest] = requests;
    if (requests.some((request) => JSON.stringify(request) !== JSON.stringify(firstRequest))) {
      throw new Error('The SDK sent different requests for the same photo.');
    }
    if (firstRequest.body.includes(DUMMY_API_KEY)) {
      throw new Error('The request body contains the API key.');
    }

    const counter = { count: 0 };
    const requestBody = replaceString(
      JSON.parse(firstRequest.body),
      TINY_PNG_DATA_URL,
      IMAGE_URL_PLACEHOLDER,
      counter,
    );
    if (counter.count !== 1) {
      throw new Error(`Expected one image data URL in the body, found ${counter.count}.`);
    }

    // The app never sent two of the headers captured in Node: the SDK sets user-agent only
    // outside browsers, and browsers drop Cookie, a forbidden request header.
    const { authorization, cookie, 'user-agent': userAgent, ...headers } = firstRequest.headers;
    if (authorization !== `Bearer ${DUMMY_API_KEY}`) {
      throw new Error('Unexpected authorization header format.');
    }
    if (!userAgent || cookie !== '') {
      throw new Error('Expected a user-agent header and an empty cookie header from the SDK.');
    }

    const modelCatalog = {
      default_model: aiModels.DEFAULT_RECOGNITION_MODEL,
      models: aiModels.RECOGNITION_MODEL_IDS.map((id) => ({
        id,
        supports_temperature: aiModels.supportsRecognitionTemperature(id),
      })),
    };

    await mkdir(OUTPUT_DIR, { recursive: true });
    await writeFile(path.join(OUTPUT_DIR, 'prompt.txt'), buildRecognitionPrompt(), 'utf8');
    await writeJson('output_schema.json', RECOGNITION_RESPONSE_JSON_SCHEMA);
    await writeJson('request_body.json', requestBody);
    await writeJson('request_headers.json', {
      method: firstRequest.method,
      url: firstRequest.url,
      headers: { ...headers, authorization: `Bearer ${API_KEY_PLACEHOLDER}` },
    });
    await writeJson('model_catalog.json', modelCatalog);
    await writeJson('validation_cases.json', validationCases);
    await writeJson('service_cases.json', serviceCases);

    console.log(
      `Wrote ${validationCases.length} validation cases and ${serviceCases.length} service cases ` +
        `(${requests.length} captured requests) to ${path.relative(process.cwd(), OUTPUT_DIR)}.`,
    );
  } finally {
    await server.close();
  }
};

await main();
