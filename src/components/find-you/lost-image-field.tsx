"use client";

import Image from "next/image";
import { WandSparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { categories, type Category, type LostImageKind } from "@/lib/find-you";
import { createLostIllustration, illustrationColors, suggestIllustrationColor, type IllustrationColor } from "@/lib/lost-illustration";
import { type PhotoAnalysis, PhotoDescriptionField } from "./photo-description-field";
import { SelectField } from "./select-fields";
import styles from "./lost-image-field.module.css";

export type LostImage = { file: Blob; kind: LostImageKind; preview: string };

export function LostImageField({
  title, category, image, onImageChange, analysisEnabled, pending, onPendingChange, onAnalysis,
}: {
  title: string;
  category: string;
  image?: LostImage;
  onImageChange: (image: LostImage | undefined) => void;
  analysisEnabled: boolean;
  pending: boolean;
  onPendingChange: (pending: boolean) => void;
  onAnalysis: (result: PhotoAnalysis | null) => void;
}) {
  const [colorChoice, setColorChoice] = useState<IllustrationColor>();
  const color = colorChoice ?? suggestIllustrationColor(title);
  const [error, setError] = useState("");
  const preview = image?.preview;
  useEffect(() => {
    if (preview) return () => URL.revokeObjectURL(preview);
  }, [preview]);

  function pickImage(file: Blob | undefined, kind: LostImageKind) {
    setError("");
    onImageChange(file && { file, kind, preview: URL.createObjectURL(file) });
  }

  function generate() {
    setError("");
    if (title.trim().length < 2 || !Object.hasOwn(categories, category)) {
      setError("물건 이름과 종류를 먼저 입력해 주세요.");
      return;
    }
    try {
      pickImage(createLostIllustration(title.trim(), category as Category, color), "illustration");
    } catch {
      setError("참고 이미지를 만들지 못했어요. 다시 시도해 주세요.");
    }
  }

  return (
    <section className={styles.field} aria-labelledby="lost-image-heading">
      <h2 id="lost-image-heading">게시글 이미지 <span>선택</span></h2>
      <PhotoDescriptionField showCaptureDate pending={pending} analysisEnabled={analysisEnabled}
        onPendingChange={onPendingChange} onAnalysis={onAnalysis}
        onPhotoSelected={(file) => pickImage(file, "uploaded")} />
      {image?.kind !== "uploaded" && (
        <div className={styles.generator}>
          <p>사진이 없으면 물건 이름과 종류로 참고 이미지를 만들 수 있어요.</p>
          <div>
            <label htmlFor="illustration-color">물건 색상</label>
            <SelectField id="illustration-color" value={color} onChange={(event) => setColorChoice(event.target.value as IllustrationColor)}>
              {Object.entries(illustrationColors).map(([key, value]) => <option key={key} value={key}>{value.label}</option>)}
            </SelectField>
            <button className="secondary-button" type="button" disabled={pending} onClick={generate}>
              <WandSparkles size={17} aria-hidden />{image ? "다시 만들기" : "참고 이미지 만들기"}
            </button>
          </div>
        </div>
      )}
      {error && <p className="input-error" role="alert">{error}</p>}
      {image && (
        <figure className={styles.preview}>
          <Image src={image.preview} alt={image.kind === "illustration" ? "생성한 참고 이미지" : "선택한 사진"} width={180} height={180} unoptimized />
          <figcaption>
            {image.kind === "illustration" ? "만든 참고 이미지" : "등록할 사진"}
            {image.kind === "illustration" && <button className="text-button" type="button"
              onClick={() => pickImage(undefined, "illustration")}>이미지 빼기</button>}
          </figcaption>
        </figure>
      )}
    </section>
  );
}
