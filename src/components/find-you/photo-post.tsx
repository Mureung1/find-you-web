import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { categories } from "@/lib/find-you";
import { type exampleDetail } from "@/lib/example-catalog";
import { ExampleVisual } from "./example-visual";
import { PostChatButton } from "./post-chat-button";
import styles from "./post-detail.module.css";

export function PhotoPost({ post }: { post: NonNullable<ReturnType<typeof exampleDetail>> }) {
  const { kind } = post;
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
            <span className={styles.status}>{kind === "lost" ? "찾는 중" : "보관 중"}</span>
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
          <div className={styles.contact}>
            <PostChatButton itemId={post.id} kind={kind} managed />
            <p className={styles.muted}>게시판 담당자와의 1:1 채팅입니다.</p>
          </div>
          <details className={styles.sources}>
            <summary>출처 및 게시글 정보</summary>
            <p>공개 사진을 바탕으로 지역과 날짜, 상황을 재구성한 글입니다.</p>
            <a href={post.source === "portal"
              ? "https://www.data.go.kr/data/15057670/openapi.do"
              : "https://www.data.go.kr/data/15058696/openapi.do"}>
              경찰청 {post.source === "portal" ? "포털기관" : "경찰관서"} 습득물 정보
            </a>
          </details>
        </div>
      </article>
    </main>
  );
}
