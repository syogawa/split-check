// Все суммы — целые копейки. Парсинг строки с рублями в копейки без float-накопления.
export const parseMoney = (text: string): number => {
  const clean = text.replace(/\s/g, "").replace(",", ".");
  if (!/^\d*\.?\d*$/.test(clean) || clean === "" || clean === ".") return 0;
  const [whole, frac = ""] = clean.split(".");
  return Number(whole || "0") * 100 + Number((frac + "00").slice(0, 2));
};

export const toRubles = (kop: number): string => {
  const w = Math.floor(kop / 100);
  const c = kop % 100;
  return c === 0 ? String(w) : `${w}.${String(c).padStart(2, "0")}`;
};

export const parseQty = (text: string): number =>
  Math.max(0, Math.floor(Number(text.replace(",", ".")) || 0));
