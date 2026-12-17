import { notFound, redirect } from "next/navigation";
import { exampleDetail } from "@/lib/example-catalog";

export default async function PreviousPhotoLink({ params }: { params: Promise<{ kind: string; itemId: string }> }) {
  const { kind, itemId } = await params;
  if ((kind !== "lost" && kind !== "found") || !exampleDetail(kind, itemId)) notFound();
  redirect(`/${kind}/${itemId}`);
}
