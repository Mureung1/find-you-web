"use client";

import { UserRound } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useSession } from "@/hooks/use-session";

export function AccountLink({ className = "nav-link account-link", showIcon = true, signedIn }: {
  className?: string;
  showIcon?: boolean;
  signedIn?: boolean;
}) {
  const session = useSession(signedIn === undefined);
  const pathname = usePathname();

  return (
    <Link className={className} href="/login" aria-current={pathname === "/login" ? "page" : undefined}>
      {showIcon && <UserRound size={17} aria-hidden />}
      {(signedIn ?? Boolean(session?.user)) ? "내 계정" : "로그인"}
    </Link>
  );
}
