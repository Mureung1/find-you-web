"use client";

import { Camera, ChevronDown, FileText, House, LocateFixed, MapPin, MessageCircle, Plus, Search, ShieldCheck, SlidersHorizontal, X } from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { type FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { rankPhotos } from "@/lib/photo-search";
import { useLocations } from "@/hooks/use-locations";
import { useSession } from "@/hooks/use-session";
import { suggestedItemKeywords } from "@/lib/catalog-keywords";
import { descriptionQuery, examplePage, type ExamplePage } from "@/lib/example-catalog";
import { cleanQuery, closestItem } from "@/lib/text-search";
import { ApiError, categories, type Category, type FoundItem, foundItemPath, foundPageSize, foundStatusLabels, foundThumbnailUrl, type LostItem, lostItemPath, lostItemPhoto, requestApi } from "@/lib/find-you";
import { AccountLink } from "./account-link";
import { ExampleBoard } from "./example-board";
import { NeighborhoodPicker, regionPrefix } from "./neighborhood-picker";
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
type SearchRequest = { filters: typeof defaults };
type SearchResult<T> = { request?: SearchRequest; items: T[] | null };
type CategoryGroup = (typeof categoryGroups)[number];
type FoundSearchResult = SearchResult<FoundItem> & { category: CategoryGroup | null; page: number };
type SearchPhoto = { file: File; preview: string; includeUploads?: boolean };
type ImageSearchResult = SearchResult<CatalogItem> & {
  photo: SearchPhoto; ownerId?: string; category: CategoryGroup | null; error?: string;
};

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
  if (item.status === "reference") return null;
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

function ItemCard({ item, today }: { item: CatalogItem; today: string }) {
  const { label: category } = categories[item.category];
  const href = item.kind === "found" ? foundItemPath(item.item_id) : lostItemPath(item.item_id);
  return (
    <li id={item.item_id}>
      <Link className={styles.card} href={href}>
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
      </Link>
    </li>
  );
}

export function LostExplorer({ initialItems, initialFoundItems, initialExamples, date, view }: {
  initialItems: LostItem[] | null;
  initialFoundItems: FoundItem[] | null;
  initialExamples: ExamplePage;
  date: string;
  view: CatalogView;
}) {
  const [keywordDraft, setKeywordDraft] = useState("");
  const [category, setCategory] = useState<CategoryGroup | null>(null);
  const [submitted, setRequest] = useState<SearchRequest>();
  const [semantic, setSemantic] = useState<{ query: string; item?: string; failed?: boolean }>();
  const [lostResult, setLostResult] = useState<SearchResult<LostItem>>();
  const [foundResult, setFoundResult] = useState<FoundSearchResult>();
  const [foundPage, setFoundPage] = useState(0);
  const [samplePage, setSamplePage] = useState(0);
  const [photo, setPhoto] = useState<SearchPhoto>();
  const [imageResult, setImageResult] = useState<ImageSearchResult>();
  const [ranked, setRanked] = useState<{ preview: string; order: string[]; ai: boolean; error?: boolean }>();
  const [progress, setProgress] = useState(0);
  const [photoValidation, setPhotoValidation] = useState("");
  const [filtersOpen, setFiltersOpen] = useState(false);
  const keywordInput = useRef<HTMLInputElement>(null);
  const imageInput = useRef<HTMLInputElement>(null);
  const imageButton = useRef<HTMLButtonElement>(null);
  const results = useRef<HTMLElement>(null);
  const { locations, loading: locationsLoading, error: locationsError, retry: retryLocations } = useLocations();
  const session = useSession();
  const ownerId = view === "lost" ? undefined : session?.user?.user_id;
  const publicFoundPhotoSearch = session?.public_found_image_search_available === true;
  const canSearchFoundPhotos = Boolean(ownerId || publicFoundPhotoSearch);
  const filters = submitted?.filters ?? defaults;
  const query = cleanQuery(filters.q);
  const description = useMemo(() => descriptionQuery(query), [query]);
  const result = semantic?.query === query ? semantic : undefined;
  const meaning = result?.item;
  const request = useMemo(() => {
    if (!submitted) return undefined;
    const q = meaning ? [description?.color, meaning].filter(Boolean).join(" ") : query;
    return { filters: { ...submitted.filters, q } };
  }, [submitted, query, description, meaning]);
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
    if (!photo?.includeUploads || (view === "found" && !canSearchFoundPhotos)) return;
    const controller = new AbortController();
    const params = new URLSearchParams(Object.entries(request?.filters ?? defaults).filter(([, value]) => value));
    params.set("view", view);
    category?.categories.forEach((value) => params.append("categories", value));
    requestApi<CatalogItem[]>(`catalog/image-search?${params}`, {
      method: "POST",
      headers: { "Content-Type": photo.file.type },
      body: photo.file,
      signal: controller.signal,
    }).then((items) => {
      if (!controller.signal.aborted) setImageResult({ photo, ownerId, request, category, items });
    }).catch((failure) => {
      if (controller.signal.aborted) return;
      const error = failure instanceof ApiError && failure.status < 500
        ? failure.message : "사진 검색에 실패했습니다.";
      setImageResult({ photo, ownerId, request, category, items: null, error });
    });
    return () => controller.abort();
  }, [canSearchFoundPhotos, category, ownerId, photo, request, view]);

  useEffect(() => {
    if (!photo?.preview) return;
    const controller = new AbortController();
    const preview = photo.preview;
    rankPhotos(preview, controller.signal, setProgress).then(result => {
      if (!controller.signal.aborted) setRanked({ preview, ...result });
    }).catch(() => {
      if (!controller.signal.aborted) setRanked({ preview, order: [], ai: false, error: true });
    });
    return () => {
      controller.abort();
      URL.revokeObjectURL(preview);
    };
  }, [photo?.preview]);

  const lostItems = view === "found" ? [] : !request ? initialItems
    : lostResult?.request === request ? lostResult.items : undefined;
  const foundItems = view === "lost" ? [] : !request && !category && foundPage === 0 ? initialFoundItems
    : foundResult && foundResult.request === request && foundResult.category === category && foundResult.page === foundPage
      ? foundResult.items : undefined;
  const compareText = !photo && description && !result && lostItems?.length === 0 && foundItems?.length === 0;
  useEffect(() => {
    if (!compareText || !description) return;
    const controller = new AbortController();
    closestItem(description.text, controller.signal).then(item => {
      if (!controller.signal.aborted) setSemantic({ query, item: item ?? undefined });
    }).catch(() => {
      if (!controller.signal.aborted) setSemantic({ query, failed: true });
    });
    return () => controller.abort();
  }, [compareText, description, query]);
  const nextFoundPage = (foundItems?.length ?? 0) > foundPageSize;
  const activeImageResult = photo && imageResult?.photo === photo && imageResult.request === request
    && imageResult.ownerId === ownerId && imageResult.category === category ? imageResult : undefined;
  const combined: CatalogItem[] = photo ? activeImageResult?.items ?? [] : [
    ...(foundPage === 0 ? lostItems ?? [] : []), ...(foundItems?.slice(0, foundPageSize) ?? []),
  ];
  if (!photo && foundItems?.length) combined.sort((left, right) => right.event_date.localeCompare(left.event_date));
  const items = category ? combined.filter((item) => category.categories.includes(item.category)) : combined;
  const ranking = ranked?.preview === photo?.preview ? ranked : undefined;
  const loadingItems = photo ? !ranking || Boolean(photo.includeUploads && !activeImageResult)
    : compareText || lostItems === undefined || foundItems === undefined;
  const searchFailed = photo ? ranking?.error || activeImageResult?.items === null : lostItems === null || foundItems === null;
  const neighborhood = filters.region ? `${regionPrefix}${filters.region}` : filters.location_id;
  const neighborhoodName = filters.region || locations.find(({ location_id }) => location_id === filters.location_id)?.dong;
  const hasFilters = Boolean(neighborhood || category || filters.q || photo);
  const resultsSubject = [neighborhoodName, category?.label].filter(Boolean).join(" ");
  const resultsTitle = photo ? "사진 검색 결과"
    : filters.q ? `‘${filters.q}’ 검색 결과` : [resultsSubject, activeView.title].filter(Boolean).join(" ");
  const examples = useMemo(() => {
    if (photo && !ranking) return null;
    if (!photo && !request && !category && samplePage === 0) return initialExamples;
    return examplePage(view, samplePage, request?.filters, category?.categories, ranking?.order);
  }, [photo, ranking, request, category, initialExamples, view, samplePage]);
  const hasExamples = Boolean(examples?.total);
  const showCount = !loadingItems && !searchFailed;
  const partialCount = !photo && (nextFoundPage || foundPage > 0);
  const suggestions = suggestedItemKeywords([
    ...(initialItems ?? []).map(item => item.title),
    ...(initialFoundItems ?? []).map(item => item.title),
    ...initialExamples.posts.map(item => item.name),
  ]);
  const showRail = !photo && suggestions.length > 0;

  function applySearch(query: string) {
    if (result?.failed) setSemantic(undefined);
    setFoundPage(0);
    setSamplePage(0);
    setRequest({ filters: { ...filters, q: query } });
    results.current?.focus({ preventScroll: true });
    results.current?.scrollIntoView({ block: "start" });
  }

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    applySearch(keywordDraft.trim());
  }

  function searchByPhoto(file?: File) {
    if (!file) return;
    if (!file.size || file.size > 8 * 1024 * 1024 || !["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
      setPhotoValidation("8MB 이하의 JPEG·PNG·WebP 사진을 선택해 주세요.");
      return;
    }
    setPhotoValidation("");
    setRanked(undefined);
    setProgress(0);
    setPhoto({ file, preview: URL.createObjectURL(file) });
    applySearch(filters.q);
  }

  function removePhoto() {
    setPhoto(undefined);
    setImageResult(undefined);
    setPhotoValidation("");
    setRequest({ filters });
    imageButton.current?.focus();
  }

  function clearSearch(reload: boolean) {
    setKeywordDraft("");
    setCategory(null);
    setFoundPage(0);
    setSamplePage(0);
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
    setFoundPage(0);
    setSamplePage(0);
    setRequest({ filters: {
      ...filters,
      region: isRegion ? value.slice(regionPrefix.length) : "",
      location_id: isRegion ? "" : value,
    } });
  }

  function changeCategory(group: CategoryGroup | null) {
    setCategory(group);
    setFoundPage(0);
    setSamplePage(0);
  }

  function changeFoundPage(page: number) {
    setFoundPage(page);
    results.current?.focus({ preventScroll: true });
    results.current?.scrollIntoView({ block: "start" });
  }

  return (
    <div className={styles.home}>
      <header className={styles.homeHeader}>
        <div className={styles.headerInner}>
          <SiteBrand className={styles.homeBrand} onHome={goHome} />
          <form className={styles.search} role="search" aria-label={activeView.title} onSubmit={search}>
            <label className="sr-only" htmlFor="keyword">{activeView.title} 검색어</label>
            <input ref={keywordInput} id="keyword" name="q" type="search" value={keywordDraft} maxLength={100}
              enterKeyHint="search" placeholder="물건·동네 검색" onChange={(event) => setKeywordDraft(event.currentTarget.value)} />
            <button type="submit" aria-label="검색"><Search size={20} aria-hidden /></button>
            <button type="button" ref={imageButton} className={styles.imageSearchButton}
              aria-label="사진으로 검색" title="사진으로 검색 · 처음 사용 시 약 101MB 다운로드"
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
          <div className={styles.resultsHeading} data-view={view}>
            <h1 id="results-heading">{resultsTitle}</h1>
            <div className={styles.registerActions}>
              <Link href={activeView.writeHref} className={`primary-button ${styles.register}`}>
                <Plus size={18} aria-hidden />{activeView.writeLabel}
              </Link>
              {view === "all" && (
                <Link href={views.found.writeHref} className={`secondary-button ${styles.register}`}>
                  <ShieldCheck size={18} aria-hidden />{views.found.writeLabel}
                </Link>
              )}
            </div>
          </div>
          {photoValidation && <p className={styles.locationError} role="alert">{photoValidation}</p>}
          {!photo && meaning && <p role="status">설명과 의미가 가까운 ‘{meaning}’ 게시글을 찾았어요.</p>}
          {!photo && result?.failed && <p role="alert">의미 검색을 불러오지 못했어요. 물건 이름으로 검색하거나 다시 시도해 주세요.</p>}
          {photo && <div className={styles.imageSearchSummary}>
            <Image src={photo.preview} alt="검색에 사용한 사진" width={42} height={42} unoptimized />
            <div>
              <strong>{!ranking ? "사진 분석 중" : ranking.error ? "검색 오류" : ranking.ai ? "비슷한 사진순" : "AI를 불러오지 못해 색상으로 비교했어요"}</strong>
              <span>{photo.file.name}</span>
            </div>
            <button type="button" onClick={removePhoto} aria-label="검색 사진 제거"><X size={17} aria-hidden /></button>
          </div>}
          {photo?.file && !photo.includeUploads && (view !== "found" || canSearchFoundPhotos) && (
            <button className="text-button" type="button" onClick={() => setPhoto({ ...photo, includeUploads: true })}>
              사진을 서버로 보내 회원 게시글도 검색
            </button>
          )}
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
              {hasFilters && <button type="button" onClick={reset}>초기화</button>}
              {showCount && <span role="status">
                {partialCount ? `${items.length + (examples?.posts.length ?? 0)}건 표시` : `총 ${items.length + (examples?.total ?? 0)}건`}
              </span>}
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
                {compareText ? "설명과 비슷한 물건을 찾고 있어요. 처음에는 약 123MB를 내려받습니다."
                  : !photo ? "게시글을 불러오는 중입니다." : ranking ? "등록글을 검색하고 있어요…"
                  : progress === 100 ? "기기에서 사진을 분석하고 있어요…" : `사진 분석 준비 중 · ${progress}%`}
              </p>}
              {searchFailed && <div className={styles.resultMessage} role="alert">
                <p>{ranking?.error ? "사진을 읽거나 비교할 수 없어요. 다른 사진으로 시도해 주세요." : activeImageResult?.error ?? "일부 게시글을 불러오지 못했습니다."}</p>
                <button type="button" className="secondary-button" onClick={() => ranking?.error ? removePhoto() : setRequest({ filters })}>다시 검색</button>
              </div>}
              {!loadingItems && !searchFailed && !hasExamples && items.length === 0 && <div className={styles.resultMessage} role="status">
                <p>{photo ? "조건에 맞는 사진이 있는 게시글이 없어요." : hasFilters ? "조건에 맞는 게시글이 없어요."
                  : view === "found" ? "등록된 공개 습득글이 없어요." : "등록된 공개 게시글이 없어요."}</p>
                {hasFilters && <button type="button" className="secondary-button" onClick={reset}>검색·필터 초기화</button>}
              </div>}
              {items.length > 0 && (
                <ul className={styles.cards} role="list">
                  {items.map((item) => (
                    <ItemCard key={item.item_id} item={item} today={date} />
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
              {examples && hasExamples && (
                <ExampleBoard examples={examples} page={samplePage} onPage={setSamplePage} />
              )}
            </div>
            {showRail && (
              <aside className={`${styles.rail} ${styles.suggestions}`} aria-labelledby="suggestions-heading">
                <h2 id="suggestions-heading"><Search size={20} aria-hidden />추천 검색어</h2>
                <div className={styles.chips}>
                  {suggestions.map((keyword) => (
                    <button type="button" key={keyword} aria-pressed={filters.q === keyword} onClick={() => {
                      setKeywordDraft(keyword);
                      applySearch(keyword);
                    }}>{keyword}</button>
                  ))}
                </div>
              </aside>
            )}
          </div>
          <p className={styles.photoCredit}>
            사진 출처 · 경찰청 <a href="https://www.data.go.kr/data/15057670/openapi.do">포털기관</a> 및{" "}
            <a href="https://www.data.go.kr/data/15058696/openapi.do">경찰관서 습득물 정보</a>
          </p>
        </section>
      </main>

      <MobileNavigation view={view} onHome={goHome} />
    </div>
  );
}
