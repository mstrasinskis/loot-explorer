import type { Location } from './assistantApi';

// The texts of a location the browser did not give. Each names the two ways out: allowing
// location access, or naming a place in the question.
export const LOCATION_DENIED_MESSAGE =
  'The browser did not share your location, so the assistant cannot answer this. Allow location access for this site in the browser and try again, or name a place in your question.';
export const LOCATION_UNAVAILABLE_MESSAGE =
  'This browser cannot share your location here, so the assistant cannot answer this. Open the app over HTTPS and allow location access, or name a place in your question.';
export const LOCATION_FAILED_MESSAGE =
  'Your location could not be found, so the assistant cannot answer this. Try again, or name a place in your question.';

// Two decimals, about a kilometre: enough for the weather, and not the person's address.
const round = (degrees: number): number => Math.round(degrees * 100) / 100;

/**
 * Ask the browser for the person's location, which it may ask the person to allow, and return it
 * rounded. A refusal or a failure rejects with an Error whose message is for the user.
 */
export const readLocation = (): Promise<Location> =>
  new Promise((resolve, reject) => {
    // The Geolocation API exists only in a secure context: HTTPS, or localhost.
    if (!window.isSecureContext || !('geolocation' in navigator)) {
      reject(new Error(LOCATION_UNAVAILABLE_MESSAGE));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords }) =>
        resolve({ latitude: round(coords.latitude), longitude: round(coords.longitude) }),
      (error) =>
        reject(
          new Error(
            error.code === error.PERMISSION_DENIED
              ? LOCATION_DENIED_MESSAGE
              : LOCATION_FAILED_MESSAGE,
          ),
        ),
      { enableHighAccuracy: false, maximumAge: 10 * 60_000, timeout: 15_000 },
    );
  });
