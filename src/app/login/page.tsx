import type { Metadata } from "next";
import Image from "next/image";
import { GoogleLoginPanel } from "@/components/find-you/google-login";
import styles from "@/components/find-you/google-login.module.css";

export const metadata: Metadata = {
  title: "로그인",
  referrer: "no-referrer-when-downgrade",
};

export default async function LoginPage({ searchParams }: {
  searchParams: Promise<{ error?: string; post?: string | string[] }>;
}) {
  const { error, post } = await searchParams;
  const postPath = typeof post === "string" && /^\/(?:lost|found)\/[\w-]{1,120}$/.test(post) ? post : undefined;

  return (
    <main className={`shell ${styles.page}`} aria-labelledby="login-heading">
      <div className={styles.card}>
        <div className={styles.visual}>
          <Image src="/images/neighborhood-search.webp" alt="" fill
            sizes="(max-width: 680px) 225px, 380px" className={styles.illustration} />
        </div>
        <GoogleLoginPanel googleError={error === "google"} postPath={postPath} />
      </div>
    </main>
  );
}
