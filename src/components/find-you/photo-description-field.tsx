"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, type Category, requestApi } from "@/lib/find-you";

export type PhotoAnalysis = {
  title: string | null;
  category: Category | null;
  captured_on: string | null;
  description: string;
};

export function PhotoDescriptionField({ showCaptureDate, pending, onPendingChange, onAnalysis, onUseDescription }: {
  showCaptureDate: boolean;
  pending: boolean;
  onPendingChange: (pending: boolean) => void;
  onAnalysis: (result: PhotoAnalysis | null) => void;
  onUseDescription?: (description: string) => void;
}) {
  const [photo, setPhoto] = useState<File>();
  const [result, setResult] = useState<PhotoAnalysis>();
  const [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);

  async function describe(selected: File | undefined) {
    if (request.current) return;
    setError("");
    setResult(undefined);
    if (!selected) {
      onAnalysis(null);
      return;
    }
    if (selected.size === 0 || selected.size > 8 * 1024 * 1024) {
      setError("8MB 이하의 사진을 선택해 주세요.");
      onAnalysis(null);
      return;
    }

    const controller = new AbortController();
    request.current = controller;
    onPendingChange(true);
    try {
      const analysis = await requestApi<PhotoAnalysis>("photo-description", {
        method: "POST",
        headers: { "Content-Type": selected.type },
        body: selected,
        signal: controller.signal,
      });
      if (!controller.signal.aborted) {
        setResult(analysis);
        onAnalysis(analysis);
      }
    } catch (failure) {
      if (!controller.signal.aborted) {
        onAnalysis(null);
        setError(failure instanceof ApiError && failure.status < 500
          ? failure.message
          : "사진 설명을 만들 수 없어요. 잠시 뒤 다시 시도하거나 직접 입력해 주세요.");
      }
    } finally {
      request.current = null;
      if (!controller.signal.aborted) onPendingChange(false);
    }
  }

  return (
    <div className="photo-description-field">
      <label className="form-field" htmlFor="description-photo">자동 입력에 사용할 사진 (선택)</label>
      <p id="description-photo-help">사진을 선택하면 물건 종류와 이름을 분석해요. JPEG·PNG·WebP, 8MB 이하.</p>
      <input id="description-photo" type="file" accept="image/jpeg,image/png,image/webp"
        aria-describedby="description-photo-help" disabled={pending}
        onChange={(event) => {
          const selected = event.currentTarget.files?.[0];
          setPhoto(selected);
          void describe(selected);
        }} />
      {pending && <p role="status">사진을 분석하고 있어요…</p>}
      {error && <p className="input-error" role="alert">{error}</p>}
      {error && photo && photo.size > 0 && photo.size <= 8 * 1024 * 1024 && (
        <div className="photo-description-actions">
          <button type="button" className="secondary-button" onClick={() => void describe(photo)}>다시 분석</button>
        </div>
      )}
      {result && (
        <>
          <div role="status">
            <p><strong>사진 설명</strong> {result.description}</p>
            {showCaptureDate && (
              <p>{result.captured_on
                ? `사진 촬영일은 ${result.captured_on}이에요. 실제 분실일을 확인해 주세요.`
                : "사진에 사용할 수 있는 촬영일이 없어요. 분실일을 직접 입력해 주세요."}</p>
            )}
          </div>
          {result.title && onUseDescription && (
            <div className="photo-description-actions">
              <button type="button" className="secondary-button" onClick={() => onUseDescription(result.description)}>
                식별 특징에 추가
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
