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
import { categories, type LostDetail, lostItemPhoto } from "@/lib/find-you";

export const metadata: Metadata = { title: "분실글 상세" };

export default async function LostPostPage({ params }: { params: Promise<{ itemId: string }> }) {
  const { itemId } = await params;
  const post = exampleDetail("lost", itemId);
  if (post) return <PhotoPost post={post} />;
  const session = (await cookies()).get("find_you_session");
  const response = await fetch(`${backendOrigin()}/api/lost-items/${encodeURIComponent(itemId)}`, {
    cache: "no-store",
    headers: session && { Cookie: `${session.name}=${encodeURIComponent(session.value)}` },
    signal: AbortSignal.timeout(5000),
  }).catch(() => null);
  if (response?.status === 404) notFound();
  if (!response?.ok) return <main className="shell form-page">
    <h1>분실글을 불러오지 못했어요.</h1>
    <Link href="/" className="secondary-button">홈으로</Link>
  </main>;

  const item: LostDetail = await response.json();
  const photo = lostItemPhoto(item);
  const { label: category, icon: Icon } = categories[item.category];
  const source = item.example_source;
  return (
    <main className={`shell ${styles.page}`}>
      <Link className={styles.back} href="/"><ArrowLeft size={17} aria-hidden />홈으로</Link>
      <article className={styles.post}>
        <figure className={styles.visual}>
          {photo ? <Image src={photo.src} fill sizes="(max-width: 680px) 94vw, 480px"
            alt={`${item.title} ${photo.label}`} unoptimized={photo.unoptimized} /> : <Icon size={66} strokeWidth={1.4} aria-hidden />}
        </figure>
        <div className={styles.content}>
          <div>
            <span className={styles.status}>{item.status === "searching" ? "찾는 중" : "찾음 완료"}</span>
            <h1>{item.title}</h1>
            {item.image_kind === "illustration" && <p className={styles.muted}>작성자가 만든 참고 이미지</p>}
          </div>
          <dl className={styles.meta}>
            <div><dt>물건 종류</dt><dd>{category}</dd></div>
            <div><dt>분실 동네</dt><dd>{item.location.region} {item.location.dong}</dd></div>
            <div><dt>분실일</dt><dd><time dateTime={item.event_date}>{item.event_date}</time></dd></div>
          </dl>
          {item.description && <section className={styles.description} aria-labelledby="post-description">
            <h2 id="post-description">물건 설명과 특징</h2>
            <p>{item.description}</p>
          </section>}
          {source && <details className={styles.sources}>
            <summary>출처 및 사진 정보</summary>
            <p>동네·분실일·상태는 시연용이며, 사진은 생성한 참고 이미지입니다.</p>
            <p>원자료 습득일 <time dateTime={source.found_on}>{source.found_on}</time></p>
            <a href={source.url}>{source.name}</a>
          </details>}
          {item.chat_available && <div className={styles.contact}>
            <PostChatButton itemId={item.item_id} kind="lost" isAuthor={item.is_author} />
          </div>}
        </div>
      </article>
    </main>
  );
}
