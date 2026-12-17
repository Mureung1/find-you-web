import type { Metadata } from "next";
import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ExampleVisual } from "@/components/find-you/example-visual";
import styles from "@/components/find-you/post-detail.module.css";
import { exampleDetail } from "@/lib/example-catalog";
import { categories } from "@/lib/find-you";

export const metadata: Metadata = {
  title: "예시 게시글",
  robots: { index: false, follow: false },
};

export default async function ExamplePage({ params }: { params: Promise<{ kind: string; itemId: string }> }) {
  const { kind, itemId } = await params;
  if (kind !== "lost" && kind !== "found") notFound();
  const post = exampleDetail(kind, itemId);
  if (!post) notFound();
  const action = kind === "lost" ? "분실" : "습득";
  return (
    <main className={`shell ${styles.page}`}>
      <Link href={`/${kind}`} className={styles.back}>
        <ArrowLeft size={17} aria-hidden />{action}했어요 게시판
      </Link>
      <article className={styles.post}>
        <figure className={styles.visual}>
          <ExampleVisual post={post} />
        </figure>
        <div className={styles.content}>
          <div>
            <span className={styles.status}>{action} 예시</span>
            <h1>{post.color} {post.name}</h1>
          </div>
          <dl className={styles.meta}>
            <div><dt>물건 종류</dt><dd>{categories[post.category].label}</dd></div>
            <div><dt>{action} 동네</dt><dd>{post.location.region} {post.location.dong}</dd></div>
            <div><dt>{action} 장소</dt><dd>{post.place}</dd></div>
            <div><dt>{action}일</dt><dd><time dateTime={post.date}>{post.date}</time></dd></div>
          </dl>
          <section className={styles.description}>
            <h2>{action} 상황</h2>
            <p>{post.description}</p>
          </section>
          <p className={styles.muted}>동네와 상황은 시연용으로 구성했습니다. 사진 출처는{" "}
            <a className="underline" href={post.source === "portal"
              ? "https://www.data.go.kr/data/15057670/openapi.do"
              : "https://www.data.go.kr/data/15058696/openapi.do"}>
              경찰청 {post.source === "portal" ? "포털기관" : "경찰관서"} 습득물 정보
            </a>입니다.</p>
        </div>
      </article>
    </main>
  );
}
