import {
  Armchair, BatteryCharging, BookOpen, BriefcaseBusiness, Camera, CupSoda, Dog, Fan, Footprints,
  Gamepad2, Glasses, Guitar, Handbag, HardDrive, IdCard, Keyboard, KeyRound, Laptop, Luggage,
  Mouse, NotebookPen, PenLine, Plug, ShoppingBag, Smartphone, Speaker, Tablet, Usb, Watch,
  type LucideIcon,
} from "lucide-react";
import Image from "next/image";
import { categories, type Category } from "@/lib/find-you";

const photos: Partial<Record<string, string>> = {
  "흰색 무선 이어폰": "white-earbuds",
  "갈색 장지갑": "brown-wallet",
  "검정색 접이식 우산": "black-folding-umbrella",
  "초록색 교통카드": "green-transit-card",
  "보라색 백팩": "purple-backpack",
  "회색 목도리": "gray-scarf",
};

const palettes: Partial<Record<string, [background: string, ink: string]>> = {
  검정색: ["#e5e9ea", "#303b40"],
  흰색: ["#f7f7f3", "#626d71"],
  남색: ["#e3eaf6", "#314d78"],
  파란색: ["#dfedf9", "#35689a"],
  초록색: ["#e2f1e8", "#326c58"],
  빨간색: ["#fae5e2", "#a04442"],
  보라색: ["#eee8f5", "#71548a"],
  회색: ["#eef0f3", "#606975"],
  갈색: ["#f5eadd", "#845733"],
  분홍색: ["#f9e6ef", "#a04970"],
  베이지색: ["#f5efe4", "#856943"],
  노란색: ["#fcf2d4", "#906911"],
};

const itemIcons: Partial<Record<string, LucideIcon>> = {
  휴대폰: Smartphone,
  "휴대폰 케이스": Smartphone,
  태블릿: Tablet,
  노트북: Laptop,
  보조배터리: BatteryCharging,
  "휴대폰 충전기": Plug,
  "블루투스 스피커": Speaker,
  스마트워치: Watch,
  손목시계: Watch,
  "디지털 카메라": Camera,
  액션캠: Camera,
  "전자책 단말기": BookOpen,
  "무선 마우스": Mouse,
  "접이식 키보드": Keyboard,
  "USB 메모리": Usb,
  "외장 하드": HardDrive,
  터치펜: PenLine,
  "휴대용 게임기": Gamepad2,
  "휴대용 선풍기": Fan,
  학생증: IdCard,
  사원증: IdCard,
  "도서관 회원증": IdCard,
  텀블러: CupSoda,
  안경: Glasses,
  선글라스: Glasses,
  안경집: Glasses,
  "열쇠 꾸러미": KeyRound,
  "자동차 스마트키": KeyRound,
  필통: PenLine,
  만년필: PenLine,
  수첩: NotebookPen,
  운동화: Footprints,
  실내화: Footprints,
  에코백: ShoppingBag,
  토트백: Handbag,
  숄더백: Handbag,
  "노트북 가방": BriefcaseBusiness,
  "서류 가방": BriefcaseBusiness,
  캐리어: Luggage,
  "접이식 장바구니": ShoppingBag,
  "반려견 목줄": Dog,
  "기타 케이스": Guitar,
  스케치북: NotebookPen,
  "휴대용 독서대": BookOpen,
  "접이식 의자": Armchair,
};

export function ExampleVisual({ name, category, color }: { name: string; category: Category; color: string }) {
  const photo = photos[`${color} ${name}`];
  if (photo) {
    return <Image src={`/images/lost-items/${photo}.webp`} alt="" fill unoptimized style={{ objectFit: "cover" }} />;
  }

  const Icon = itemIcons[name] ?? categories[category].icon;
  const [background, ink] = palettes[color] ?? ["var(--teal-soft)", "var(--teal-dark)"];
  return (
    <span className="absolute inset-0 grid place-items-center" style={{ background, color: ink }} aria-hidden>
      <Icon className="h-auto w-[30%] max-w-28" strokeWidth={1.5} />
    </span>
  );
}
