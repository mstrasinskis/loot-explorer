// Type-level checks that the API's recognition enums equal the frontend's own unions.
// When the backend changes one, `tsc` fails here until the frontend follows.
import type { ItemMaterial } from '../features/inventory';
import type { ItemCategory } from '../itemCategory';
import type { ItemColor } from '../itemColor';
import type { ItemOrientation } from '../itemOrientation';
import type { ItemSize } from '../itemSize';
import type { VolumeCompressibility } from '../itemVolumeEstimate';
import type { components } from './schema.gen';

type ApiDetectedItem = components['schemas']['DetectedItem'];
type ApiVolumeEstimate = components['schemas']['VolumeEstimate'];

// True only for identical types. A plain `extends` would accept a subset.
type Equals<A, B> =
  (<T>() => T extends A ? 1 : 2) extends <T>() => T extends B ? 1 : 2 ? true : false;
type Expect<T extends true> = T;

export type RecognitionEnumChecks = [
  Expect<Equals<ApiDetectedItem['category'], ItemCategory>>,
  Expect<Equals<ApiDetectedItem['color'], ItemColor>>,
  Expect<Equals<ApiDetectedItem['material'], ItemMaterial>>,
  Expect<Equals<ApiDetectedItem['orientation'], ItemOrientation>>,
  Expect<Equals<ApiDetectedItem['size'], ItemSize>>,
  Expect<Equals<ApiVolumeEstimate['compressibility'], VolumeCompressibility>>,
];
