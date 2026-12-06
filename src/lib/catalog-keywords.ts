const itemNames: ReadonlyArray<readonly [string, RegExp]> = [
  ["휴대폰 케이스", /(?:휴대전화|휴대폰|핸드폰|스마트폰)케이스/u],
  ["무선이어폰", /(?:무선|블루투스)이어폰/u],
  ["이어폰", /이어폰/u],
  ["헤드폰", /헤드폰/u],
  ["휴대폰", /휴대전화|휴대폰|핸드폰|스마트폰/u],
  ["보조배터리", /보조배터리/u],
  ["충전기", /충전기/u],
  ["노트북", /노트북|랩탑|랩톱/u],
  ["태블릿", /태블릿/u],
  ["카메라", /카메라/u],
  ["스피커", /스피커/u],
  ["키보드", /키보드/u],
  ["마우스", /마우스/u],
  ["지갑", /(?:카드|장|반|동전)?지갑/u],
  ["카드", /카드/u],
  ["신분증", /신분증/u],
  ["현금", /현금/u],
  ["상품권", /상품권/u],
  ["우산", /우산/u],
  ["열쇠", /열쇠/u],
  ["안경", /안경/u],
  ["선글라스", /선글라스/u],
  ["텀블러", /텀블러|워터보틀|보온병|보냉병|물병|물통/u],
  ["필통", /필통|연필통|펜케이스/u],
  ["책", /책/u],
  ["시계", /시계/u],
  ["반지", /반지/u],
  ["목걸이", /목걸이/u],
  ["귀걸이", /귀걸이/u],
  ["장갑", /장갑|글러브/u],
  ["목도리", /목도리|머플러|스카프|넥워머/u],
  ["모자", /모자/u],
  ["패딩", /패딩/u],
  ["외투", /외투/u],
  ["운동화", /운동화/u],
  ["백팩", /백팩|배낭/u],
  ["쇼핑백", /쇼핑백/u],
  ["에코백", /에코백/u],
  ["크로스백", /크로스백/u],
  ["캐리어", /캐리어/u],
  ["가방", /가방/u],
  ["파우치", /파우치/u],
  ["의자", /의자/u],
  ["인형", /인형/u],
  ["헬멧", /헬멧/u],
];

function itemName(title: string): string | undefined {
  let text = "";
  let noteDepth = 0;
  for (const char of title.normalize("NFKC")) {
    if (char === "(" || char === "[") noteDepth += 1;
    else if (char === ")" || char === "]") noteDepth = Math.max(0, noteDepth - 1);
    else if (noteDepth === 0) text += char;
  }
  const compact = text.replace(/\s+/gu, "");
  let firstIndex = compact.length;
  let name: string | undefined;
  for (const [keyword, pattern] of itemNames) {
    const index = compact.search(pattern);
    if (index >= 0 && index < firstIndex) {
      name = keyword;
      firstIndex = index;
    }
  }
  return name;
}

export function suggestedItemKeywords(titles: readonly string[]): string[] {
  const keywords = new Set<string>();
  for (const title of titles) {
    const name = itemName(title);
    if (name) keywords.add(name);
    if (keywords.size === 8) break;
  }
  return [...keywords];
}
