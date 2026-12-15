"use client";

import { CircleCheck, LocateFixed, Plus, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { type FormEvent, useCallback, useState } from "react";
import { useLocations } from "@/hooks/use-locations";
import { useNeighborhoodPosition } from "@/hooks/use-neighborhood-position";
import { useSession } from "@/hooks/use-session";
import { ApiError, foundItemPath, lostItemPath, postApi, requestApi } from "@/lib/find-you";
import { uploadFoundPhoto, type ClaimQuery } from "@/lib/management";
import { ClaimForm } from "./claim-form";
import { type LostImage, LostImageField } from "./lost-image-field";
import { NeighborhoodPicker, regionPrefix } from "./neighborhood-picker";
import { type PhotoAnalysis, PhotoDescriptionField } from "./photo-description-field";
import { CategorySelect } from "./select-fields";
import neighborhoodStyles from "./neighborhood-picker.module.css";

const modes = {
  lost: { title: "분실물 등록", icon: Plus, intro: "잃어버린 물건과 마지막으로 본 동네를 알려 주세요.", endpoint: "lost-items" },
  found: { title: "습득물 등록", icon: ShieldCheck, intro: "물건을 주운 동네를 선택하고, 주인만 알 수 있는 특징을 따로 남겨 주세요.", endpoint: "found-items" },
  match: { title: "특징으로 찾기", icon: LocateFixed, intro: "분실한 지역과 물건 종류, 기억나는 특징으로 후보를 찾아보세요. 동을 모르면 시·군·구 전체를 선택할 수 있어요.", endpoint: "candidates/check" },
};

type Outcome = {
  message: string;
  candidate?: boolean;
  query?: ClaimQuery;
  itemId?: string;
  published?: boolean;
  photoError?: string;
};
type ItemField = { value: string; fromPhoto?: boolean };
type AutoFields = { category: ItemField; title: ItemField; eventDate: ItemField };

function updateFromPhoto(current: ItemField, atSelection: ItemField, suggestion: string | null): ItemField {
  if (current !== atSelection) return current;
  if (suggestion) return { value: suggestion, fromPhoto: true };
  return current.fromPhoto ? { value: "" } : current;
}

export function ItemForm({ mode }: { mode: keyof typeof modes }) {
  const { locations, loading, error: locationsError, retry } = useLocations();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [outcome, setOutcome] = useState<Outcome>();
  const [expiredSession, setExpiredSession] = useState(false);
  const [locationValue, setLocationValue] = useState("");
  const [autoFields, setAutoFields] = useState<AutoFields>({
    category: { value: "" }, title: { value: "" }, eventDate: { value: "" },
  });
  const [photoPending, setPhotoPending] = useState(false);
  const [lostImage, setLostImage] = useState<LostImage>();
  const [foundPhoto, setFoundPhoto] = useState<File>();
  const [publishConsent, setPublishConsent] = useState(false);
  const [featuresInput, setFeaturesInput] = useState("");
  const isMatch = mode === "match";
  const isLost = mode === "lost";
  const boardUrl = isLost ? "/lost" : "/found";
  const boardName = isLost ? "분실했어요" : "습득했어요";
  const session = useSession();
  const loginRequired = !isMatch && (expiredSession || Boolean(session?.google_client_id && !session.user));
  const selectLocation = useCallback((value: string) => {
    setLocationValue(value);
    setError("");
    setOutcome(undefined);
  }, []);
  const position = useNeighborhoodPosition(isLost && session !== undefined && !loginRequired, selectLocation);
  const settings = modes[mode];
  const Icon = settings.icon;

  function editField(name: keyof AutoFields, value: string) {
    setAutoFields((current) => ({ ...current, [name]: { value } }));
    if (name !== "eventDate") {
      setLostImage((current) => current?.kind === "illustration" ? undefined : current);
    }
  }

  function applyPhotoAnalysis(result: PhotoAnalysis | null) {
    setAutoFields((current) => ({
      category: updateFromPhoto(current.category, autoFields.category, result?.category ?? null),
      title: updateFromPhoto(current.title, autoFields.title, result?.title ?? null),
      eventDate: isLost
        ? updateFromPhoto(current.eventDate, autoFields.eventDate, result?.captured_on ?? null)
        : current.eventDate,
    }));
  }

  function addPhotoDescription(description: string) {
    if (featuresInput.includes(description)) return;
    const combined = [featuresInput.trim(), description].filter(Boolean).join("\n");
    if (combined.length > 500) {
      setError("식별 특징을 500자 이내로 줄인 뒤 설명을 추가해 주세요.");
      return;
    }
    setFeaturesInput(combined);
    setError("");
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || photoPending) return;

    const form = event.currentTarget;
    const fields = new FormData(form);
    const title = String(fields.get("title") ?? "").trim();
    const features = String(fields.get("features") ?? "").trim();
    const description = String(fields.get("description") ?? "").trim();
    const eventDate = String(fields.get("event_date") ?? "");
    const today = new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Seoul" }).format(new Date());
    const consent = fields.has("consent_to_publish");
    setError("");
    setOutcome(undefined);

    if (!locationValue) return setError(isMatch ? "검색 결과에서 지역을 선택해 주세요." : "동네 검색 결과에서 동네를 선택해 주세요.");
    if (!isMatch && title.length < 2) return setError("물건 이름을 두 글자 이상 입력해 주세요.");
    if (!isLost && features.length < 2) return setError("물건 특징을 두 글자 이상 입력해 주세요.");
    if (!isMatch && eventDate > today) return setError("오늘 또는 이전 날짜를 선택해 주세요.");

    const category = String(fields.get("category") ?? "");
    setBusy(true);
    try {
      if (isMatch) {
        const scope = locationValue.startsWith(regionPrefix)
          ? { region: locationValue.slice(regionPrefix.length) } : { location_id: locationValue };
        const query: ClaimQuery = { ...scope, category, features };
        const { has_candidate } = await postApi<{ has_candidate: boolean }>(settings.endpoint, query);
        setOutcome({
          candidate: has_candidate,
          query: has_candidate ? query : undefined,
          message: has_candidate ? "입력한 조건에 맞는 후보가 있어요." : "입력한 조건에 맞는 후보가 없어요.",
        });
      } else {
        const details = { location_id: locationValue, category, title, event_date: eventDate, consent_to_publish: consent };
        const result = isLost && lostImage ? await requestApi<{ item_id: string }>("lost-items/with-image", {
          method: "POST",
          headers: {
            "Content-Type": lostImage.file.type,
            "X-Lost-Item": encodeURIComponent(JSON.stringify(details)),
            "X-Image-Kind": lostImage.kind,
            ...(description && { "X-Lost-Description": btoa(String.fromCharCode(...new TextEncoder().encode(description))) }),
          },
          body: lostImage.file,
        }) : await postApi<{ item_id: string }>(settings.endpoint,
          isLost ? { ...details, description } : { ...details, features });
        const saved: Outcome = {
          itemId: result.item_id, published: consent,
          message: consent ? `‘${boardName}’ 게시판에 글을 올렸어요.` : "비공개로 등록했어요.",
        };
        if (mode === "found" && foundPhoto) {
          // The post already exists. A failed upload must not resubmit the registration.
          try {
            await uploadFoundPhoto(result.item_id, foundPhoto);
            saved.message += " 사진은 비공개로 저장했어요.";
          } catch (failure) {
            saved.photoError = failure instanceof ApiError && failure.status < 500
              ? `사진을 저장하지 못했어요. ${failure.message} 내 글에서 사진을 추가해 주세요.`
              : "사진 저장 여부를 확인할 수 없어요. 내 글에서 사진을 확인해 주세요.";
          }
        }
        setOutcome(saved);
      }
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) {
        setExpiredSession(true);
        return;
      }
      setError(failure instanceof ApiError && [413, 415, 422].includes(failure.status)
        ? failure.message
        : isMatch ? "후보 확인에 실패했습니다. 다시 시도해 주세요." : "등록에 실패했습니다. 다시 시도해 주세요.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="shell form-page">
      <div className="form-intro">
        <span className="form-icon"><Icon size={25} aria-hidden /></span>
        <h1>{settings.title}</h1>
        <p>{settings.intro}</p>
      </div>
      {isMatch && session?.demo_mode && <aside className="demo-panel">
        <strong>데모 검색</strong>
        <p>서울 마포구 성산동 · 생활용품 · 손잡이에 별 스티커</p>
        <p>위 조건은 후보가 있어요. 동네를 연남동으로 바꾸면 후보가 없어요.</p>
      </aside>}
      {!isMatch && session === undefined ? (
        <p role="status">로그인 상태를 확인하고 있어요.</p>
      ) : loginRequired ? (
        <section className="form-panel">
          <p>Google 계정으로 로그인한 뒤 등록할 수 있어요.</p>
          <div><Link href="/login" className="primary-button">로그인</Link></div>
        </section>
      ) : !isMatch && outcome ? (
        <section className="form-panel completion" role="status">
          <CircleCheck size={31} aria-hidden />
          <p>{outcome.message}</p>
          {outcome.photoError && <p className="input-error" role="alert">{outcome.photoError}</p>}
          <div className="form-actions">
            {session?.user && outcome.itemId && <Link className="primary-button" href={`/my-items#${outcome.itemId}`}>
              {isLost || foundPhoto ? "내 글 보기" : "내 글에서 사진 추가"}
            </Link>}
            <Link href={outcome.published && outcome.itemId
              ? (isLost ? lostItemPath(outcome.itemId) : foundItemPath(outcome.itemId)) : boardUrl} className="secondary-button">
              {outcome.published ? "게시한 글 보기" : `${boardName} 게시판`}
            </Link>
          </div>
        </section>
      ) : (
        <form className="form-panel" onSubmit={submit} onChange={() => { setError(""); setOutcome(undefined); }} aria-busy={busy}>
          <fieldset className="form-fields" disabled={busy}>
            {mode === "found" && (session?.user || session?.photo_description_available) && (
              <PhotoDescriptionField mode="found" pending={photoPending} onPendingChange={setPhotoPending}
                analysisEnabled={session.photo_description_available}
                onPhotoSelected={session.user ? setFoundPhoto : undefined}
                onAnalysis={applyPhotoAnalysis} onUseDescription={addPhotoDescription} />
            )}
            <div className="field-grid">
              <div className="form-field">
                <label htmlFor="item-neighborhood">{isMatch ? "검색 지역" : "동네"}</label>
                {isLost && (
                  <div className={neighborhoodStyles.mobilePosition}>
                    <button type="button" className="secondary-button"
                      disabled={position.pending || loading || locationsError} onClick={position.find}>
                      <LocateFixed size={16} aria-hidden />현재 위치로 동네 설정
                    </button>
                    {position.message && <p role="status">{position.message}</p>}
                  </div>
                )}
                <NeighborhoodPicker id="item-neighborhood" name={isMatch ? undefined : "location_id"} locations={locations}
                  value={locationValue} required includeRegions={isMatch} includeParentRegions={isMatch} disabled={loading || locationsError}
                  onEdit={isLost ? position.cancel : undefined}
                  onChange={(value) => { if (isLost) position.cancel(); selectLocation(value); }}
                  placeholder={loading ? "지역 불러오는 중" : isMatch ? "예: 마포구 또는 성산동" : "예: 마포구 성산동"} />
              </div>
              <label className="form-field">물건 종류
                <CategorySelect name="category" placeholder="물건 종류 선택" required value={autoFields.category.value}
                  onChange={(event) => editField("category", event.currentTarget.value)} />
              </label>
            </div>
            {locationsError && <p className="input-error" role="alert">
              동네 목록을 불러오지 못했습니다. <button className="text-button" type="button" onClick={retry}>다시 불러오기</button>
            </p>}
            {!loading && !locationsError && !locations.length && <p role="status">선택할 수 있는 동네가 없습니다.</p>}
            {!isMatch && <div className="field-grid name-date-grid">
              <label className="form-field">물건 이름
                <input name="title" placeholder="예: 흰색 무선 이어폰" required minLength={2} maxLength={80}
                  value={autoFields.title.value} onChange={(event) => editField("title", event.currentTarget.value)} />
              </label>
              <label className="form-field">{isLost ? "분실일" : "습득일"}
                <input name="event_date" type="date" required value={autoFields.eventDate.value}
                  onChange={(event) => editField("eventDate", event.currentTarget.value)} />
              </label>
            </div>}
            {!isLost && <label className="form-field">{isMatch ? "기억나는 특징" : "비공개 식별 특징"}
              <textarea name="features" placeholder="예: 손잡이에 별 스티커" rows={4} required minLength={2} maxLength={500}
                value={featuresInput} onChange={(event) => setFeaturesInput(event.currentTarget.value)} />
            </label>}
            {isLost && <label className="form-field">물건 설명과 특징 (선택)
              <textarea name="description" rows={4} maxLength={1000}
                placeholder="예: 짙은 초록색 물병이고 손잡이에 작은 스티커가 붙어 있어요." />
            </label>}
            {isLost && <LostImageField title={autoFields.title.value} category={autoFields.category.value}
              image={lostImage} onImageChange={setLostImage} analysisEnabled={Boolean(session?.photo_description_available)}
              pending={photoPending} onPendingChange={setPhotoPending} onAnalysis={applyPhotoAnalysis} />}
            {!isMatch && <label className="consent-box">
              <input type="checkbox" name="consent_to_publish" checked={publishConsent}
                onChange={(event) => setPublishConsent(event.target.checked)} />
              <span><strong>‘{boardName}’ 게시판에 공개하는 데 동의해요.</strong>
                <span>{isLost
                  ? "동의하면 이름, 종류, 동네, 날짜, 상태, 설명과 첨부 이미지가 공개됩니다. 연락처나 신분증 번호 등 개인정보는 가려 주세요."
                  : "물건 이름, 종류, 동네, 날짜, 상태가 공개됩니다. 사진과 식별 특징은 비공개로 보관돼요."}</span>
              </span>
            </label>}
          </fieldset>
          {error && <p role="alert" className="input-error">{error}</p>}
          {isMatch && outcome && <div className={`match-outcome${outcome.candidate ? " has-candidate" : ""}`} role="status">
            <strong>후보 확인 결과</strong><p>{outcome.message}</p>
          </div>}
          <div className="form-actions">
            <Link className="secondary-button" href={isMatch ? "/" : boardUrl}>
              {isMatch ? "분실글 탐색" : "게시판 보기"}
            </Link>
            <button className="primary-button" type="submit" disabled={busy || photoPending || loading || locationsError || !locations.length}>
              {busy ? (isMatch ? "확인 중…" : "등록 중…")
                : isMatch ? "후보 확인" : publishConsent ? "게시하기" : "비공개로 저장"}
            </button>
          </div>
        </form>
      )}
      {isMatch && outcome?.query && <ClaimForm query={outcome.query} />}
    </main>
  );
}
