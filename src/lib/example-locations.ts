import { backendOrigin } from "./backend-origin";
import type { Location } from "./find-you";

export async function loadExampleLocations(): Promise<Location[] | null> {
  try {
    const response = await fetch(`${backendOrigin()}/api/locations`, {
      next: { revalidate: 86_400 },
      signal: AbortSignal.timeout(3500),
    });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}
