import { ChevronDown, MapPin } from "lucide-react";
import Link from "next/link";
import { useRef } from "react";
import { examplePageSize, type ExamplePage } from "@/lib/example-catalog";
import { ExampleVisual } from "./example-visual";
import styles from "./lost-explorer.module.css";

export function ExampleBoard({ examples, page, onPage, disabled }: {
  examples: ExamplePage;
  page: number;
  onPage: (page: number) => void;
  disabled: boolean;
}) {
  const heading = useRef<HTMLElement>(null);
  const pages = Math.ceil(examples.total / examplePageSize);
  function changePage(next: number) {
    if (disabled || next < 0 || next >= pages || !Number.isInteger(next)) return;
    onPage(next);
    heading.current?.focus({ preventScroll: true });
    heading.current?.scrollIntoView({ block: "start" });
  }

  return (
    <details className={styles.examples} open>
      <summary ref={heading}>
        <span>예시 게시글 <strong>{examples.total.toLocaleString("ko-KR")}건</strong></span>
        <ChevronDown size={16} aria-hidden />
      </summary>
      <ul className={styles.cards} aria-label="예시 게시글">
        {examples.posts.map(post => (
          <li key={post.kind + post.id}>
            <Link className={styles.card} href={`/examples/${post.kind}/${post.id}`} prefetch={false}>
              <span className={styles.cardIcon}>
                <ExampleVisual name={post.name} color={post.color} category={post.category} />
                <span className={styles.status}>{post.kind === "lost" ? "분실" : "습득"} 예시</span>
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
        <nav className={styles.examplePages} aria-label="예시 게시글 페이지">
          <button type="button" className="secondary-button" disabled={disabled || page === 0}
            onClick={() => changePage(page - 1)}>이전</button>
          <form onSubmit={event => {
            event.preventDefault();
            changePage(Number(new FormData(event.currentTarget).get("page")) - 1);
          }}>
            <input key={page} aria-label="이동할 예시 페이지" name="page" type="number" inputMode="numeric"
              defaultValue={page + 1} required min={1} max={pages} disabled={disabled} />
            <span> / {pages.toLocaleString("ko-KR")}</span>
            <button type="submit" disabled={disabled}>이동</button>
          </form>
          <button type="button" className="secondary-button" disabled={disabled || page === pages - 1}
            onClick={() => changePage(page + 1)}>다음</button>
        </nav>
      )}
    </details>
  );
}
