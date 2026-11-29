export const isSbpLink = (s: string): boolean =>
  /^https?:\/\/\S+\.\S+/.test(s.trim());

export const isPhone = (s: string): boolean => {
  const d = s.replace(/\D/g, "");
  return (
    d.length === 11 &&
    (d[0] === "7" || d[0] === "8") &&
    /^[+\d\s()\-]+$/.test(s.trim())
  );
};

export const isContact = (s: string): boolean => isSbpLink(s) || isPhone(s);
