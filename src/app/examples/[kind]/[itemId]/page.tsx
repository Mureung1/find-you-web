import type { Metadata } from "next";
import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ExampleVisual } from "@/components/find-you/example-visual";
import styles from "@/components/find-you/post-detail.module.css";
import { exampleDetail } from "@/lib/example-catalog";
import { loadExampleLocations } from "@/lib/example-locations";
import { categories } from "@/lib/find-you";

export const metadata: Metadata = {
  title: "예시 게시글",
  robots: { index: false, follow: false },
};

export default async function ExamplePage({ params }: { params: Promise<{ kind: string; itemId: string }> }) {
  const { kind, itemId } = await params;
  if (kind !== "lost" && kind !== "found") notFound();
  const locations = await loadExampleLocations();
  if (!locations) return <main className="shell form-page">
    <h1>예시 글의 동네 정보를 불러오지 못했어요.</h1>
    <Link href={`/${kind}`} className="secondary-button">게시판으로</Link>
  </main>;
  const post = exampleDetail(locations, kind, itemId);
  if (!post) notFound();
  const action = kind === "lost" ? "분실" : "습득";
  return (
    <main className={`shell ${styles.page}`}>
      <Link href={`/${kind}`} className={styles.back}>
        <ArrowLeft size={17} aria-hidden />{action}했어요 게시판
      </Link>
      <article className={styles.post}>
        <figure className={styles.visual}>
          <ExampleVisual name={post.name} color={post.color} category={post.category} />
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
          <p className={styles.muted}>서비스 체험용으로 만든 가상의 글입니다. 사진과 그림은 참고용입니다.</p>
        </div>
      </article>
    </main>
  );
}
