import { MapPin } from "lucide-react";
import Link from "next/link";
import { useRef } from "react";
import { examplePageSize, type ExamplePage } from "@/lib/example-catalog";
import { ExampleVisual } from "./example-visual";
import styles from "./lost-explorer.module.css";

export function ExampleBoard({ examples, page, onPage }: {
  examples: ExamplePage;
  page: number;
  onPage: (page: number) => void;
}) {
  const heading = useRef<HTMLDivElement>(null);
  const pages = Math.ceil(examples.total / examplePageSize);
  function changePage(next: number) {
    if (next < 0 || next >= pages || !Number.isInteger(next)) return;
    onPage(next);
    heading.current?.focus({ preventScroll: true });
    heading.current?.scrollIntoView({ block: "start" });
  }

  return (
    <div className={styles.examples} ref={heading} tabIndex={-1}>
      <ul className={styles.cards} aria-label="사진 게시글">
        {examples.posts.map(post => (
          <li key={post.kind + post.id}>
            <Link className={styles.card} href={`/${post.kind}/${post.id}`} prefetch={false}>
              <span className={styles.cardIcon}>
                <ExampleVisual post={post} />
                <span className={styles.status}>{post.kind === "lost" ? "찾는 중" : "보관 중"}</span>
              </span>
              <span className={styles.cardContent}>
                <span className={styles.cardTitle}>{post.color} {post.name}</span>
                <span className={styles.cardMeta}>
                  <span><MapPin size={13} aria-hidden />{post.location.region} {post.location.dong}</span>
                </span>
                <span className={styles.cardMeta}>
                  <span>{post.place}</span>
                  <span><time dateTime={post.date}>{post.date.slice(5).replace("-", ".")}</time></span>
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {pages > 1 && (
        <nav className={styles.examplePages} aria-label="사진 게시글 페이지">
          <button type="button" className="secondary-button" disabled={page === 0}
            onClick={() => changePage(page - 1)}>이전</button>
          <form onSubmit={event => {
            event.preventDefault();
            changePage(Number(new FormData(event.currentTarget).get("page")) - 1);
          }}>
            <input key={page} aria-label="이동할 페이지" name="page" type="number" inputMode="numeric"
              defaultValue={page + 1} required min={1} max={pages} />
            <span> / {pages.toLocaleString("ko-KR")}</span>
            <button type="submit">이동</button>
          </form>
          <button type="button" className="secondary-button" disabled={page === pages - 1}
            onClick={() => changePage(page + 1)}>다음</button>
        </nav>
      )}
    </div>
  );
}
