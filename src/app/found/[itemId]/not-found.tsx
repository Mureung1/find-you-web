import Link from "next/link";

export default function FoundPostNotFound() {
  return (
    <main className="shell form-page">
      <section className="form-panel">
        <h1>습득글을 찾을 수 없어요.</h1>
        <Link className="secondary-button" href="/">홈으로</Link>
      </section>
    </main>
  );
}
