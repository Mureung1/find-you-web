"use client";

import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import { ApiError, type Category, requestApi } from "@/lib/find-you";

export type PhotoAnalysis = {
  title: string | null;
  category: Category | null;
  captured_on: string | null;
  description: string;
};

export function PhotoDescriptionField({
  mode, pending, onPendingChange, onAnalysis, onUseDescription, onPhotoSelected, analysisEnabled,
}: {
  mode: "lost" | "found";
  pending: boolean;
  onPendingChange: (pending: boolean) => void;
  onAnalysis: (result: PhotoAnalysis | null) => void;
  onUseDescription?: (description: string) => void;
  onPhotoSelected?: (file: File | undefined) => void;
  analysisEnabled: boolean;
}) {
  const privateAttachment = mode === "found" && Boolean(onPhotoSelected);
  const [photo, setPhoto] = useState<File>();
  const [preview, setPreview] = useState<string>();
  const [result, setResult] = useState<PhotoAnalysis>();
  const [error, setError] = useState("");
  const request = useRef<AbortController | null>(null);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => {
    if (preview) return () => URL.revokeObjectURL(preview);
  }, [preview]);

  async function describe(selected: File | undefined) {
    if (request.current) return;
    setError("");
    setResult(undefined);
    if (!selected || !analysisEnabled) {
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

  function select(selected: File | undefined) {
    const valid = selected && selected.size > 0 && selected.size <= 8 * 1024 * 1024
      && ["image/jpeg", "image/png", "image/webp"].includes(selected.type);
    setPreview(privateAttachment && selected && valid ? URL.createObjectURL(selected) : undefined);
    if (selected && !valid) {
      if (input.current) input.current.value = "";
      setPhoto(undefined);
      setResult(undefined);
      onPhotoSelected?.(undefined);
      onAnalysis(null);
      setError("8MB 이하의 JPEG·PNG·WebP 사진을 선택해 주세요.");
      return;
    }
    setPhoto(selected);
    onPhotoSelected?.(selected);
    void describe(selected);
  }

  return (
    <div className="photo-description-field">
      <label className="form-field" htmlFor="description-photo">
        {privateAttachment ? "습득물 사진 첨부 (선택)" : onPhotoSelected ? "물건 사진 올리기" : "자동 입력에 사용할 사진 (선택)"}
      </label>
      <p id="description-photo-help">
        {privateAttachment && "사진은 작성자와 담당자만 볼 수 있어요. "}
        {analysisEnabled && "사진을 선택하면 물건 종류와 이름을 분석해요. "}JPEG·PNG·WebP, 8MB 이하.
      </p>
      <input ref={input} id="description-photo" type="file" accept="image/jpeg,image/png,image/webp"
        aria-describedby="description-photo-help" disabled={pending}
        onChange={(event) => select(event.currentTarget.files?.[0])} />
      {pending && <p role="status">사진을 분석하고 있어요…</p>}
      {error && <p className="input-error" role="alert">{error}</p>}
      {photo && (error || onPhotoSelected) && (
        <div className="photo-description-actions">
          {preview && <Image className="found-photo-preview" src={preview} alt="첨부할 습득물 사진"
            width={160} height={160} unoptimized />}
          {error && <button type="button" className="secondary-button" disabled={pending}
            onClick={() => void describe(photo)}>다시 분석</button>}
          {onPhotoSelected && <button type="button" className="text-button" disabled={pending} onClick={() => {
            if (input.current) input.current.value = "";
            select(undefined);
            input.current?.focus();
          }}>사진 빼기</button>}
        </div>
      )}
      {result && (
        <>
          <div role="status">
            <p><strong>사진 설명</strong> {result.description}</p>
            {mode === "lost" && (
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
