"use client";

import { Camera, ChevronDown, FileText, House, LocateFixed, MapPin, MessageCircle, Plus, Search, SlidersHorizontal, X } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { type FormEvent, type MouseEvent, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { useLocations } from "@/hooks/use-locations";
import { useSession } from "@/hooks/use-session";
import { ApiError, categories, type Category, type FoundItem, foundItemPath, foundPageSize, foundStatusLabels, foundThumbnailUrl, type LostItem, lostItemPath, lostItemPhoto, requestApi } from "@/lib/find-you";
import { AccountLink } from "./account-link";
import { NeighborhoodPicker, regionPrefix } from "./neighborhood-picker";
import { PostChatButton } from "./post-chat-button";
import { SiteBrand } from "./site-header";
import styles from "./lost-explorer.module.css";

const defaults = { q: "", region: "", location_id: "" };
const categoryGroups: { label: string; categories: Category[] }[] = [
  { label: "전자기기", categories: ["electronics"] },
  { label: "지갑·카드", categories: ["wallet", "card"] },
  { label: "열쇠·소지품", categories: ["accessory"] },
  { label: "가방·의류", categories: ["bag", "clothing"] },
  { label: "기타", categories: ["other"] },
];
const navigation = [
  { href: "/", label: "홈", icon: House },
  { href: "/match", label: "특징으로 찾기", icon: LocateFixed },
  { href: "/chat", label: "채팅", icon: MessageCircle },
  { href: "/my-items", label: "내 글", icon: FileText },
];
const views = {
  all: { href: "/", label: "전체", title: "전체 게시글", writeHref: "/lost/new", writeLabel: "분실물 등록" },
  found: { href: "/found", label: "습득했어요", title: "습득했어요", writeHref: "/found/new", writeLabel: "습득물 등록" },
  lost: { href: "/lost", label: "분실했어요", title: "분실했어요", writeHref: "/lost/new", writeLabel: "분실글 쓰기" },
} as const;
export type CatalogView = keyof typeof views;
type CatalogItem = (LostItem & { kind?: "lost" }) | FoundItem;
const desktopQuery = "(min-width: 761px)";

function subscribeToDesktop(notify: () => void) {
  const query = window.matchMedia(desktopQuery);
  query.addEventListener("change", notify);
  return () => query.removeEventListener("change", notify);
}

function desktopSnapshot() {
  return window.matchMedia(desktopQuery).matches;
}

type SearchRequest = { filters: typeof defaults };
type SearchResult<T> = { request?: SearchRequest; items: T[] | null };
type CategoryGroup = (typeof categoryGroups)[number];
type FoundSearchResult = SearchResult<FoundItem> & { category: CategoryGroup | null; page: number };
type SearchPhoto = { file: File; preview: string };
type ImageSearchResult = SearchResult<CatalogItem> & { photo: SearchPhoto; ownerId?: string; error?: string };

function MobileNavigation({ view, onHome }: { view: CatalogView; onHome: () => void }) {
  return (
    <nav className={styles.bottomNav} aria-label="주요 메뉴">
      {navigation.map(({ href, label, icon: Icon }) => (
        <Link key={href} href={href} onNavigate={href === "/" ? onHome : undefined}
          aria-current={href === views[view].href ? "page" : undefined}>
          <Icon size={20} aria-hidden />
          {label}
        </Link>
      ))}
    </nav>
  );
}

function dateLabel(value: string, today: string) {
  if (value === today) return "오늘";
  if (Date.parse(today) - Date.parse(value) === 86_400_000) return "어제";
  const [year, month, day] = value.split("-");
  return today.startsWith(year + "-") ? `${Number(month)}.${day}` : `${year}.${month}.${day}`;
}

function ItemStatus({ item }: { item: CatalogItem }) {
  const status = item.kind === "found" ? foundStatusLabels[item.status]
    : item.status === "searching" ? "찾는 중" : "찾음 완료";
  return <span className={styles.status} data-state={item.status}>{status}</span>;
}

function ItemVisual({ item }: { item: CatalogItem }) {
  const photo = item.kind === "found"
    ? item.has_thumbnail && { src: foundThumbnailUrl(item.item_id), unoptimized: true }
    : lostItemPhoto(item);
  const { icon: Icon } = categories[item.category];
  if (!photo) return <Icon size={56} strokeWidth={1.5} aria-hidden />;
  return (
    <Image className={item.kind === "found" ? styles.foundThumbnail : styles.postPhoto}
      src={photo.src} unoptimized={photo.unoptimized}
      alt="" fill sizes="(max-width: 760px) 46vw, (max-width: 1152px) 23vw, 272px" />
  );
}

function ItemCard({ item, today, selected, onOpen }: {
  item: CatalogItem;
  today: string;
  selected: boolean;
  onOpen?: (event: MouseEvent<HTMLButtonElement>) => void;
}) {
  const { label: category } = categories[item.category];
  const content = (
    <>
      <span className={styles.cardIcon} data-category={item.category}>
        <ItemVisual item={item} />
        <ItemStatus item={item} />
      </span>
      <span className={styles.cardContent}>
        <span className={styles.cardTitle}>{item.title}</span>
        <span className={styles.cardMeta}>
          <span><MapPin size={13} aria-hidden />{item.status === "reference" ? item.location.region : item.location.dong}</span>
          <span><time dateTime={item.event_date}>{dateLabel(item.event_date, today)}</time></span>
        </span>
        <span className={styles.cardCategory}>{category}</span>
        {item.kind === "found" ? <span className={styles.referenceLabel}>습득글</span>
          : item.image_kind === "illustration" && <span className={styles.referenceLabel}>참고 이미지</span>}
      </span>
    </>
  );
  return (
    <li id={item.item_id}>
      {onOpen ? (
        <button className={styles.card} type="button" onClick={onOpen} aria-haspopup="dialog" aria-expanded={selected}
          aria-controls={selected ? "lost-details-panel" : undefined}>{content}</button>
      ) : (
        <Link className={styles.card} href={item.kind === "found" ? foundItemPath(item.item_id) : lostItemPath(item.item_id)}>
          {content}
        </Link>
      )}
    </li>
  );
}

function ItemDetail({ item, onClose }: { item: FoundItem; onClose: () => void }) {
  const desktop = useSyncExternalStore(subscribeToDesktop, desktopSnapshot, () => false);
  const desktopPanel = useRef<HTMLElement>(null);
  const mobileDialog = useRef<HTMLDialogElement>(null);
  const { label: category } = categories[item.category];

  useEffect(() => {
    if (desktop) {
      desktopPanel.current?.focus({ preventScroll: true });
    } else if (mobileDialog.current && !mobileDialog.current.open) {
      mobileDialog.current.showModal();
    }
  }, [desktop, item.item_id]);

  const content = (
    <>
      <div className={styles.detailBanner} data-category={item.category}>
        <ItemVisual item={item} />
        <button type="button" className={styles.detailClose} aria-label="상세보기 닫기" onClick={onClose}>
          <X size={20} aria-hidden />
        </button>
      </div>
      <div className={styles.detailBody}>
        <ItemStatus item={item} />
        <h2 id="lost-details-title">{item.title}</h2>
        <dl>
          <div><dt>물건 종류</dt><dd>{category}</dd></div>
          <div><dt>동네</dt><dd>{item.location.region} {item.location.dong}</dd></div>
          <div><dt>습득일</dt><dd><time dateTime={item.event_date}>{item.event_date}</time></dd></div>
        </dl>
        {item.status === "held" && <Link className={styles.manageItem} href="/match">특징으로 찾기</Link>}
        {item.status === "reference" && <p>
          현재 보관 상태를 확인할 수 없는 공개 자료입니다.{" "}
          <a href="https://www.data.go.kr/data/15058696/openapi.do">경찰청 습득물정보</a>{" · "}
          <a href="https://www.data.go.kr/data/15057670/openapi.do">포털기관 습득물정보</a>
        </p>}
        {item.chat_available && <div className={styles.detailContact}>
          <PostChatButton itemId={item.item_id} kind="found" />
        </div>}
      </div>
    </>
  );

  return desktop ? (
    <section id="lost-details-panel" className={styles.detail} ref={desktopPanel} tabIndex={-1}
      role="dialog" aria-labelledby="lost-details-title" onKeyDown={(event) => {
        if (event.key === "Escape") onClose();
      }}>
      {content}
    </section>
  ) : (
    <dialog id="lost-details-panel" className={styles.detail} ref={mobileDialog} aria-labelledby="lost-details-title"
      onCancel={(event) => { event.preventDefault(); onClose(); }}>
      {content}
    </dialog>
  );
}

export function LostExplorer({ initialItems, initialFoundItems, date, view }: {
  initialItems: LostItem[] | null;
  initialFoundItems: FoundItem[] | null;
  date: string;
  view: CatalogView;
}) {
  const [keyword, setKeyword] = useState("");
  const [category, setCategory] = useState<CategoryGroup | null>(null);
  const [request, setRequest] = useState<SearchRequest>();
  const [lostResult, setLostResult] = useState<SearchResult<LostItem>>();
  const [foundResult, setFoundResult] = useState<FoundSearchResult>();
  const [foundPage, setFoundPage] = useState(0);
  const [photo, setPhoto] = useState<SearchPhoto>();
  const [imageResult, setImageResult] = useState<ImageSearchResult>();
  const [photoValidation, setPhotoValidation] = useState("");
  const [selected, setSelected] = useState<FoundItem>();
  const [filtersOpen, setFiltersOpen] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  const keywordInput = useRef<HTMLInputElement>(null);
  const imageInput = useRef<HTMLInputElement>(null);
  const imageButton = useRef<HTMLButtonElement>(null);
  const results = useRef<HTMLElement>(null);
  const { locations, loading: locationsLoading, error: locationsError, retry: retryLocations } = useLocations();
  const session = useSession();
  const ownerId = view === "lost" ? undefined : session?.user?.user_id;
  const filters = request?.filters ?? defaults;
  const activeView = views[view];

  useEffect(() => {
    if (photo || !request || view === "found") return;
    const controller = new AbortController();
    const params = new URLSearchParams(Object.entries(request.filters).filter(([, value]) => value));
    if (view === "lost") params.set("include_examples", "false");
    requestApi<LostItem[]>(`lost-items?${params}`, { signal: controller.signal })
      .then((items) => {
        if (!controller.signal.aborted) setLostResult({ request, items });
      })
      .catch(() => {
        if (!controller.signal.aborted) setLostResult({ request, items: null });
      });
    return () => controller.abort();
  }, [photo, view, request]);

  useEffect(() => {
    if (photo || view === "lost" || (!request && !category && foundPage === 0)) return;
    const controller = new AbortController();
    const params = new URLSearchParams(Object.entries(request?.filters ?? defaults).filter(([, value]) => value));
    params.set("limit", String(foundPageSize + 1));
    params.set("offset", String(foundPage * foundPageSize));
    category?.categories.forEach((value) => params.append("categories", value));
    requestApi<FoundItem[]>(`found-items?${params}`, { signal: controller.signal })
      .then((items) => {
        if (!controller.signal.aborted) setFoundResult({ request, category, page: foundPage, items });
      })
      .catch(() => {
        if (!controller.signal.aborted) setFoundResult({ request, category, page: foundPage, items: null });
      });
    return () => controller.abort();
  }, [category, foundPage, photo, request, view]);

  useEffect(() => {
    if (!photo || (view === "found" && !ownerId)) return;
    const controller = new AbortController();
    const params = new URLSearchParams(Object.entries(request?.filters ?? defaults).filter(([, value]) => value));
    params.set("view", view);
    requestApi<CatalogItem[]>(`catalog/image-search?${params}`, {
      method: "POST",
      headers: { "Content-Type": photo.file.type },
      body: photo.file,
      signal: controller.signal,
    }).then((items) => {
      if (!controller.signal.aborted) setImageResult({ photo, ownerId, request, items });
    }).catch((failure) => {
      if (controller.signal.aborted) return;
      const error = failure instanceof ApiError && failure.status < 500
        ? failure.message : "사진 검색에 실패했습니다.";
      setImageResult({ photo, ownerId, request, items: null, error });
    });
    return () => controller.abort();
  }, [ownerId, photo, request, view]);

  useEffect(() => {
    if (photo) return () => URL.revokeObjectURL(photo.preview);
  }, [photo]);

  const searchTerm = keyword.trim();
  useEffect(() => {
    if (searchTerm === filters.q) return;
    const timer = window.setTimeout(() => {
      setFoundPage(0);
      setRequest((previous) => ({ filters: { ...(previous?.filters ?? defaults), q: searchTerm } }));
    }, 280);
    return () => window.clearTimeout(timer);
  }, [searchTerm, filters.q]);

  const lostItems = view === "found" ? [] : !request ? initialItems
    : lostResult?.request === request ? lostResult.items : undefined;
  const foundItems = view === "lost" ? [] : !request && !category && foundPage === 0 ? initialFoundItems
    : foundResult && foundResult.request === request && foundResult.category === category && foundResult.page === foundPage
      ? foundResult.items : undefined;
  const nextFoundPage = (foundItems?.length ?? 0) > foundPageSize;
  const activeImageResult = photo && imageResult?.photo === photo && imageResult.request === request
    && imageResult.ownerId === ownerId ? imageResult : undefined;
  const combined: CatalogItem[] = photo ? activeImageResult?.items ?? [] : [
    ...(foundPage === 0 ? lostItems ?? [] : []), ...(foundItems?.slice(0, foundPageSize) ?? []),
  ];
  if (!photo && foundItems?.length) combined.sort((left, right) => right.event_date.localeCompare(left.event_date));
  const items = category ? combined.filter((item) => category.categories.includes(item.category)) : combined;
  const foundLoginRequired = Boolean(photo && view === "found" && session !== undefined && !ownerId);
  const loadingItems = photo ? !activeImageResult && !foundLoginRequired
    : lostItems === undefined || foundItems === undefined;
  const searchFailed = photo ? activeImageResult?.items === null : lostItems === null || foundItems === null;
  const neighborhood = filters.region ? `${regionPrefix}${filters.region}` : filters.location_id;
  const neighborhoodName = filters.region || locations.find(({ location_id }) => location_id === filters.location_id)?.dong;
  const hasFilters = Boolean(neighborhood || category || filters.q || photo);
  const resultsSubject = [neighborhoodName, category?.label].filter(Boolean).join(" ");
  const resultsTitle = photo ? "사진 검색 결과"
    : filters.q ? `‘${filters.q}’ 검색 결과` : [resultsSubject, activeView.title].filter(Boolean).join(" ");
  const suggestions = [...new Set([...(initialItems ?? []), ...(initialFoundItems ?? [])].map((item) => item.title))].slice(0, 8);
  const showRail = Boolean(selected || (!photo && suggestions.length));

  function applySearch(query: string) {
    setSelected(undefined);
    setFoundPage(0);
    setRequest({ filters: { ...filters, q: query } });
    results.current?.focus({ preventScroll: true });
    results.current?.scrollIntoView({ block: "start" });
  }

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    applySearch(searchTerm);
  }

  function searchByPhoto(file?: File) {
    if (!file) return;
    if (!file.size || file.size > 8 * 1024 * 1024 || !["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
      setPhotoValidation("8MB 이하의 JPEG·PNG·WebP 사진을 선택해 주세요.");
      return;
    }
    setPhotoValidation("");
    setPhoto({ file, preview: URL.createObjectURL(file) });
    applySearch(searchTerm);
  }

  function removePhoto() {
    setPhoto(undefined);
    setImageResult(undefined);
    setPhotoValidation("");
    setSelected(undefined);
    setRequest({ filters });
    imageButton.current?.focus();
  }

  function clearSearch(reload: boolean) {
    setKeyword("");
    setCategory(null);
    setSelected(undefined);
    setFoundPage(0);
    setPhoto(undefined);
    setImageResult(undefined);
    setPhotoValidation("");
    setRequest(reload ? { filters: defaults } : undefined);
  }

  function reset() {
    clearSearch(true);
    keywordInput.current?.focus();
  }

  function goHome() {
    if (view !== "all") return;
    clearSearch(false);
    setFiltersOpen(false);
    window.scrollTo({ top: 0, left: 0 });
  }

  function changeNeighborhood(value: string) {
    const isRegion = value.startsWith(regionPrefix);
    setSelected(undefined);
    setFoundPage(0);
    setRequest({ filters: {
      q: searchTerm, region: isRegion ? value.slice(regionPrefix.length) : "", location_id: isRegion ? "" : value,
    } });
  }

  function changeCategory(group: CategoryGroup | null) {
    setCategory(group);
    setSelected(undefined);
    setFoundPage(0);
  }

  function changeFoundPage(page: number) {
    setSelected(undefined);
    setFoundPage(page);
    results.current?.focus({ preventScroll: true });
    results.current?.scrollIntoView({ block: "start" });
  }

  function closeDetails() {
    setSelected(undefined);
    requestAnimationFrame(() => {
      (opener.current?.isConnected ? opener.current : results.current)?.focus({ preventScroll: true });
    });
  }

  return (
    <div className={styles.home}>
      <header className={styles.homeHeader}>
        <div className={styles.headerInner}>
          <SiteBrand className={styles.homeBrand} onHome={goHome} />
          <form className={styles.search} role="search" aria-label={activeView.title} onSubmit={search}>
            <label className="sr-only" htmlFor="keyword">{activeView.title} 검색어</label>
            <input ref={keywordInput} id="keyword" name="q" type="search" value={keyword} maxLength={100}
              enterKeyHint="search" placeholder="물건·동네 검색" onChange={(event) => {
                setKeyword(event.currentTarget.value);
                setSelected(undefined);
              }} />
            <button type="submit" aria-label="검색"><Search size={20} aria-hidden /></button>
            <button type="button" ref={imageButton} className={styles.imageSearchButton}
              aria-label="사진으로 검색" title={view === "found" ? "내 습득글 사진으로 검색" : "사진으로 검색"}
              disabled={view === "found" && !ownerId}
              onClick={() => imageInput.current?.click()}><Camera size={19} aria-hidden /></button>
            <input ref={imageInput} type="file" hidden accept="image/jpeg,image/png,image/webp"
              aria-label="검색할 사진 선택" onChange={(event) => {
                searchByPhoto(event.currentTarget.files?.[0]);
                event.currentTarget.value = "";
              }} />
          </form>
          <AccountLink className={`nav-link account-link ${styles.homeAccount}`} signedIn={Boolean(session?.user)} />
        </div>
      </header>

      <main className={styles.main}>
        <div className={styles.navigationRow}>
          <nav className={styles.services} aria-label="게시판">
            {Object.entries(views).map(([value, { href, label }]) => (
              <Link href={href} key={value} onNavigate={value === "all" ? goHome : undefined}
                aria-current={view === value ? "page" : undefined}>{label}</Link>
            ))}
          </nav>
          <nav className={styles.shortcuts} aria-label="분실물 서비스">
            <Link href="/match"><LocateFixed size={16} aria-hidden />특징으로 찾기</Link>
            <Link href="/chat"><MessageCircle size={16} aria-hidden />채팅</Link>
            <Link href="/my-items"><FileText size={16} aria-hidden />내 글</Link>
          </nav>
        </div>

        <section className={styles.results} ref={results} tabIndex={-1} aria-labelledby="results-heading">
          <div className={styles.resultsHeading}>
            <h1 id="results-heading">{resultsTitle}</h1>
            <Link href={activeView.writeHref} className={`primary-button ${styles.register}`}>
              <Plus size={18} aria-hidden />{activeView.writeLabel}
            </Link>
          </div>
          {photoValidation && <p className={styles.locationError} role="alert">{photoValidation}</p>}
          {photo && <div className={styles.imageSearchSummary}>
            <Image src={photo.preview} alt="검색에 사용한 사진" width={42} height={42} unoptimized />
            <div>
              <strong>{view === "found" ? "내 습득글 사진 유사도순" : "유사한 사진순"}</strong>
              <span title={photo.file.name}>{photo.file.name}</span>
            </div>
            <button type="button" onClick={removePhoto} aria-label="검색 사진 제거"><X size={17} aria-hidden /></button>
          </div>}
          <div className={styles.toolbar}>
            <div className={styles.toolbarControls}>
              <button type="button" className={styles.filterToggle} aria-expanded={filtersOpen} aria-controls="lost-filters"
                onClick={() => setFiltersOpen((open) => !open)}>
                <SlidersHorizontal size={17} aria-hidden />필터<ChevronDown size={14} aria-hidden />
              </button>
              <div className={styles.neighborhood}>
                <label className="sr-only" htmlFor="filter-neighborhood">동네 검색</label>
                <NeighborhoodPicker id="filter-neighborhood" value={neighborhood} locations={locations}
                  placeholder={locationsLoading ? "불러오는 중" : "전체 동네"} includeRegions
                  disabled={locationsLoading || locationsError} onChange={changeNeighborhood} />
              </div>
            </div>
            <div className={styles.resultsTools}>
              {(hasFilters || keyword) && <button type="button" onClick={reset}>초기화</button>}
              <span role="status">{!foundLoginRequired && (!loadingItems || items.length > 0) && (
                !photo && (nextFoundPage || foundPage > 0) ? `${items.length}건 표시` : `총 ${items.length}건`
              )}</span>
            </div>
          </div>
          {locationsError && <p className={styles.locationError} role="alert">
            동네를 불러오지 못했습니다. <button className="text-button" type="button" onClick={retryLocations}>다시 불러오기</button>
          </p>}
          <fieldset className={styles.filterBody} id="lost-filters" hidden={!filtersOpen}>
            <legend>물건 종류</legend>
            <div className={styles.chips}>
              <button type="button" aria-pressed={!category} onClick={() => changeCategory(null)}>전체</button>
              {categoryGroups.map((group) => (
                <button type="button" key={group.label} aria-pressed={category === group} onClick={() => changeCategory(group)}>
                  {group.label}
                </button>
              ))}
            </div>
          </fieldset>

          <div className={styles.workspace} data-rail={showRail || undefined}>
            <div aria-busy={loadingItems}>
              {loadingItems && items.length === 0 && <p className={styles.resultMessage} role="status">
                {photo ? "비슷한 사진을 찾고 있어요…" : "게시글을 불러오는 중입니다."}
              </p>}
              {searchFailed && <div className={styles.resultMessage} role="alert">
                <p>{activeImageResult?.error ?? "일부 게시글을 불러오지 못했습니다."}</p>
                <button type="button" className="secondary-button" onClick={() => setRequest({ filters })}>다시 검색</button>
              </div>}
              {foundLoginRequired && <div className={styles.resultMessage}>
                <p>내 습득글의 사진으로 검색하려면 로그인해 주세요.</p>
                <Link className="secondary-button" href="/login">로그인</Link>
              </div>}
              {!loadingItems && !searchFailed && !foundLoginRequired && items.length === 0 && <div className={styles.resultMessage} role="status">
                <p>{photo ? "조건에 맞는 사진이 있는 게시글이 없어요." : hasFilters ? "조건에 맞는 게시글이 없어요."
                  : view === "found" ? "등록된 공개 습득글이 없어요." : "등록된 공개 게시글이 없어요."}</p>
                {hasFilters && <button type="button" className="secondary-button" onClick={reset}>검색·필터 초기화</button>}
              </div>}
              {items.length > 0 && (
                <ul className={styles.cards} role="list">
                  {items.map((item) => (
                    <ItemCard key={item.item_id} item={item} today={date} selected={selected?.item_id === item.item_id}
                      onOpen={view === "found" && item.kind === "found" ? (event) => {
                        opener.current = event.currentTarget;
                        setSelected(item);
                      } : undefined} />
                  ))}
                </ul>
              )}
              {!photo && (foundPage > 0 || nextFoundPage) && (
                <nav className={styles.pagination} aria-label="습득글 페이지">
                  <button className="secondary-button" type="button" disabled={foundPage === 0 || loadingItems}
                    onClick={() => changeFoundPage(foundPage - 1)}>이전</button>
                  <span aria-current="page">{foundPage + 1}페이지</span>
                  <button className="secondary-button" type="button" disabled={!nextFoundPage || loadingItems}
                    onClick={() => changeFoundPage(foundPage + 1)}>다음</button>
                </nav>
              )}
            </div>
            {showRail && (
              <div className={styles.rail} data-selected={Boolean(selected) || undefined}>
                {selected ? <ItemDetail item={selected} onClose={closeDetails} /> : (
                  <aside className={styles.suggestions} aria-labelledby="suggestions-heading">
                    <h2 id="suggestions-heading"><Search size={20} aria-hidden />추천 검색어</h2>
                    <div className={styles.chips}>
                      {suggestions.map((title) => (
                        <button type="button" key={title} aria-pressed={filters.q === title} onClick={() => {
                          setKeyword(title);
                          applySearch(title);
                        }}>{title}</button>
                      ))}
                    </div>
                  </aside>
                )}
              </div>
            )}
          </div>
        </section>
      </main>

      <MobileNavigation view={view} onHome={goHome} />
    </div>
  );
}
