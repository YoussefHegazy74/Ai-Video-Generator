export const isRtlLanguage = (language: string | undefined | null): boolean =>
  Boolean(language && language.toLowerCase().startsWith("ar"));

export const ARABIC_FONT_STACK =
  "'Tahoma', 'Arial', 'Segoe UI', 'Arial Unicode MS', sans-serif";
export const LATIN_FONT_STACK = "'Segoe UI', Arial, sans-serif";
export const EQUATION_FONT_STACK = "'Cambria Math', 'Segoe UI', serif";

export const fontForLanguage = (language: string | undefined | null): string =>
  isRtlLanguage(language) ? ARABIC_FONT_STACK : LATIN_FONT_STACK;

export type UiText = {
  keyIdea: string;
  synchronizedExplanation: string;
  visualModel: string;
  workedExample: string;
  process: string;
  comparison: string;
  takeaway: string;
  definition: string;
  keyTakeaway: string;
  howItWorks: string;
  keyTerms: string;
  relationship: string;
  example: string;
  whyItMatters: string;
  pageFocus: string;
  panelFollows: string;
  whiteboardLesson: string;
  lesson: string;
  narration: string;
  intermediateWhiteboard: string;
  basedOn: string;
  sourceGrounded: string;
  whiteboardNoInstructor: string;
  learnByDrawing: string;
  watchIllustration: string;
};

const EN: UiText = {
  keyIdea: "Key idea",
  synchronizedExplanation: "Synchronized explanation",
  visualModel: "Visual model",
  workedExample: "Worked example",
  process: "Process",
  comparison: "Comparison",
  takeaway: "Takeaway",
  definition: "Definition",
  keyTakeaway: "Key takeaway",
  howItWorks: "How it works",
  keyTerms: "Key terms",
  relationship: "Relationship",
  example: "Example",
  whyItMatters: "Why it matters",
  pageFocus: "Page focus",
  panelFollows: "This panel follows the active narration segment.",
  whiteboardLesson: "Whiteboard lesson",
  lesson: "Lesson",
  narration: "Narration",
  intermediateWhiteboard: "Intermediate whiteboard lesson",
  basedOn: "Based on:",
  sourceGrounded: "A source-grounded lesson",
  whiteboardNoInstructor: "Whiteboard · No instructor on screen",
  learnByDrawing: "learn by drawing",
  watchIllustration: "Watch the dominant illustration build as the narration explains it.",
};

const AR: UiText = {
  keyIdea: "الفكرة الأساسية",
  synchronizedExplanation: "شرح متزامن مع الصوت",
  visualModel: "نموذج بصري",
  workedExample: "مثال محلول",
  process: "خطوات العملية",
  comparison: "مقارنة",
  takeaway: "الخلاصة",
  definition: "التعريف",
  keyTakeaway: "الخلاصة المهمة",
  howItWorks: "إزاي بيشتغل",
  keyTerms: "مصطلحات مهمة",
  relationship: "العلاقة",
  example: "مثال",
  whyItMatters: "ليه ده مهم",
  pageFocus: "تركيز الصفحة",
  panelFollows: "البانل بيتغير مع الجملة اللي بتتشرح دلوقتي.",
  whiteboardLesson: "درس وايت بورد",
  lesson: "الدرس",
  narration: "التعليق الصوتي",
  intermediateWhiteboard: "درس وايت بورد للمستوى المتوسط",
  basedOn: "مبني على:",
  sourceGrounded: "درس مبني على المصدر",
  whiteboardNoInstructor: "وايت بورد · من غير مدرّس على الشاشة",
  learnByDrawing: "اتعلم بالرسم",
  watchIllustration: "تابع الرسم الأساسي وهو بيتبني مع الشرح.",
};

export const uiText = (language: string | undefined | null): UiText =>
  isRtlLanguage(language) ? AR : EN;
