import { backendOrigin } from "@/lib/backend-origin";
import { examplePage } from "@/lib/example-catalog";
import { loadExampleLocations } from "@/lib/example-locations";
import { foundPageSize, type FoundItem, type LostItem } from "@/lib/find-you";
import { type CatalogView, LostExplorer } from "./lost-explorer";

const seoulDate = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Seoul", dateStyle: "short" });

async function loadItems<T>(path: string): Promise<T[] | null> {
  try {
    const response = await fetch(`${backendOrigin()}/api/${path}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(3500),
    });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}

export async function PublicLostCatalog({ view = "all" }: { view?: CatalogView }) {
  const [initialItems, initialFoundItems, locations] = await Promise.all([
    view === "found" ? [] : loadItems<LostItem>(view === "lost" ? "lost-items?include_examples=false" : "lost-items"),
    view === "lost" ? [] : loadItems<FoundItem>(`found-items?limit=${foundPageSize + 1}`),
    loadExampleLocations(),
  ]);
  return <LostExplorer key={view} initialItems={initialItems} initialFoundItems={initialFoundItems}
    initialExamples={examplePage(locations ?? [], view, 0)} date={seoulDate.format(new Date())} view={view} />;
}
