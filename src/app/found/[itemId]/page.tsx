import type { Metadata } from "next";
import { ArrowLeft } from "lucide-react";
import { cookies } from "next/headers";
import Image from "next/image";
import Link from "next/link";
import { notFound } from "next/navigation";
import { PhotoPost } from "@/components/find-you/photo-post";
import { exampleDetail } from "@/lib/example-catalog";
import { PostChatButton } from "@/components/find-you/post-chat-button";
import styles from "@/components/find-you/post-detail.module.css";
import { backendOrigin } from "@/lib/backend-origin";
import { categories, type FoundItem, foundStatusLabels, foundThumbnailUrl } from "@/lib/find-you";

export const metadata: Metadata = { title: "습득글 상세" };

export default async function FoundPostPage({ params }: { params: Promise<{ itemId: string }> }) {
  const { itemId } = await params;
  const post = exampleDetail("found", itemId);
  if (post) return <PhotoPost post={post} />;
  const session = (await cookies()).get("find_you_session");
  const response = await fetch(`${backendOrigin()}/api/found-items/${encodeURIComponent(itemId)}`, {
    cache: "no-store",
    headers: session && { Cookie: `${session.name}=${encodeURIComponent(session.value)}` },
    signal: AbortSignal.timeout(5000),
  }).catch(() => null);
  if (response?.status === 404) notFound();
  if (!response?.ok) return <main className="shell form-page">
    <h1>습득글을 불러오지 못했어요.</h1>
    <Link href="/" className="secondary-button">홈으로</Link>
  </main>;

  const item: FoundItem = await response.json();
  const { label: category, icon: Icon } = categories[item.category];
  return (
    <main className={`shell ${styles.page}`}>
      <Link className={styles.back} href="/"><ArrowLeft size={17} aria-hidden />홈으로</Link>
      <article className={styles.post}>
        <figure className={styles.visual}>
          {item.has_thumbnail ? <Image src={foundThumbnailUrl(item.item_id)} fill sizes="(max-width: 680px) 94vw, 480px"
            alt={`${item.title} 썸네일`} unoptimized /> : <Icon size={66} strokeWidth={1.4} aria-hidden />}
        </figure>
        <div className={styles.content}>
          <div>
            {item.status !== "reference" && <span className={styles.status}>{foundStatusLabels[item.status]}</span>}
            <h1>{item.title}</h1>
          </div>
          <dl className={styles.meta}>
            <div><dt>물건 종류</dt><dd>{category}</dd></div>
            <div><dt>습득 동네</dt><dd>{item.location.region} {item.location.dong}</dd></div>
            <div><dt>습득일</dt><dd><time dateTime={item.event_date}>{item.event_date}</time></dd></div>
          </dl>
          {(item.status === "held" || item.chat_available || item.is_author) && <div className={styles.contact}>
            {item.status === "held" && <Link className="secondary-button" href="/match">특징으로 찾기</Link>}
            {(item.chat_available || item.is_author) && <PostChatButton itemId={item.item_id} kind="found" isAuthor={item.is_author} />}
          </div>}
        </div>
      </article>
    </main>
  );
}
