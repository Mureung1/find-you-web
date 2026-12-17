import Image from "next/image";
import type { ExamplePost } from "@/lib/example-catalog";

export function ExampleVisual({ post }: { post: ExamplePost }) {
  return (
    <Image src={`/images/photo-examples/${post.id}.jpg`} alt={`${post.color} ${post.name}`}
      fill unoptimized style={{ objectFit: "contain", backgroundColor: "#f1f3f1" }} />
  );
}
