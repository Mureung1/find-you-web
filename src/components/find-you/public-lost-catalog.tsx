import { backendOrigin } from "@/lib/backend-origin";
import type { LostItem } from "@/lib/find-you";
import { type CatalogView, LostExplorer } from "./lost-explorer";

const seoulDate = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Seoul", dateStyle: "short" });

async function loadLostItems(board: boolean): Promise<LostItem[] | null> {
  try {
    const search = board ? "?include_examples=false" : "";
    const response = await fetch(`${backendOrigin()}/api/lost-items${search}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(3500),
    });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}

export async function PublicLostCatalog({ view = "all" }: { view?: CatalogView }) {
  const initialItems = view === "found" ? [] : await loadLostItems(view === "lost");
  return <LostExplorer key={view} initialItems={initialItems} date={seoulDate.format(new Date())} view={view} />;
}
