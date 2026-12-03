export const cleanText = (value: string | null | undefined): string => {
  if (!value) {
    return "";
  }
  return value
    .replace(/\uFFFD/g, '"')
    .replace(/\s+/g, " ")
    .trim();
};

export const cleanMultilineText = (value: string | null | undefined): string => {
  if (!value) {
    return "";
  }
  return value
    .replace(/\uFFFD/g, '"')
    .split(/\r?\n/)
    .map((line) => line.replace(/[ \t]+/g, " ").trim())
    .filter(Boolean)
    .join("\n");
};
