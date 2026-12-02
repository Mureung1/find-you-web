"use client";

import { LocateFixed, MapPin, Megaphone, MessageCircle, Plus, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { AccountLink } from "./account-link";

export function SiteBrand({ className, onHome }: { className?: string; onHome?: () => void }) {
  return (
    <Link href="/" onNavigate={onHome} className={className ? `brand ${className}` : "brand"} aria-label="Find you 홈">
      <span className="brand-mark"><MapPin size={23} strokeWidth={2.4} aria-hidden /></span>
      <span>Find <span className="brand-accent">you</span></span>
    </Link>
  );
}

export function SiteHeader() {
  const pathname = usePathname();
  if (pathname === "/" || pathname === "/lost" || pathname === "/found") return null;

  return (
    <header className="site-header">
      <div className="shell header-inner">
        <SiteBrand />
        <nav className="header-nav" aria-label="주요 메뉴">
          <Link href="/lost" className="nav-link">
            <Megaphone size={17} aria-hidden />분실했어요
          </Link>
          <Link href="/match" className="nav-link" aria-current={pathname === "/match" ? "page" : undefined}>
            <LocateFixed size={17} aria-hidden />특징으로 찾기
          </Link>
          <Link href="/found" className="nav-link" aria-current={pathname === "/found/new" ? "location" : undefined}>
            <ShieldCheck size={17} aria-hidden />습득했어요
          </Link>
          <Link href="/lost/new" className="nav-link nav-primary" aria-current={pathname === "/lost/new" ? "page" : undefined}>
            <Plus size={17} aria-hidden />분실물 등록
          </Link>
        </nav>
        <div className="header-account-actions">
          <Link className="nav-link" href="/chat" aria-current={pathname.startsWith("/chat") ? "location" : undefined}>
            <MessageCircle size={17} aria-hidden />채팅
          </Link>
          <AccountLink />
        </div>
      </div>
    </header>
  );
}
