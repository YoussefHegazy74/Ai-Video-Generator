import React from "react";
import { interpolate } from "remotion";
import type { ExplanationCard, KeyPoint, VisualItem } from "./types";
import { cleanText } from "./text";
import { TYPOGRAPHY } from "./typography";
import {
  EQUATION_FONT_STACK,
  fontForLanguage,
  isRtlLanguage,
  uiText,
  type UiText,
} from "./i18n";

const TEAL = "#0f766e";
const AMBER = "#d97706";
const NAVY = "#0b1f38";
const SLATE = "#475569";

const labelFor = (item: VisualItem, t: UiText): string => {
  switch (item.purpose) {
    case "illustrate_example":
      return t.workedExample;
    case "show_process":
      return t.process;
    case "compare_alternatives":
      return t.comparison;
    case "summarize_key_idea":
      return t.takeaway;
    default:
      return t.visualModel;
  }
};

const exactTextFor = (values: string[]): string[] =>
  values
    .map((value) => cleanText(value))
    .filter(
      (value) =>
        value.length > 0 &&
        value.length <= 120 &&
        !/(?:show|present|describe|proposed|invented|source claim)/i.test(value),
    )
    .slice(0, 3);

const SectionLabel: React.FC<{
  children: React.ReactNode;
  rtl?: boolean;
}> = ({ children, rtl }) => (
  <div
    style={{
      fontSize: TYPOGRAPHY.sectionLabel,
      fontWeight: 800,
      letterSpacing: rtl ? 0 : 1.5,
      color: "#64748b",
      textTransform: rtl ? "none" : "uppercase",
      marginBottom: 3,
      direction: rtl ? "rtl" : "ltr",
      textAlign: rtl ? "right" : "left",
    }}
  >
    {children}
  </div>
);

const CardBody: React.FC<{
  card: ExplanationCard;
  language: string;
  t: UiText;
}> = ({ card, language, t }) => {
  const rtl = isRtlLanguage(language);
  const definition = cleanText(card.definition);
  const steps = card.howItWorks.map((step) => cleanText(step)).filter(Boolean);
  const terms = card.keyTerms.map((term) => cleanText(term)).filter(Boolean);
  const relationship = cleanText(card.relationship);
  const formula = cleanText(card.formula);
  const example = cleanText(card.example);
  const takeaway = cleanText(card.takeaway);
  const why = cleanText(card.whyItMatters);
  const definitionFont =
    definition.length > 260
      ? TYPOGRAPHY.panelDefinition - 1.5
      : definition.length > 180
        ? TYPOGRAPHY.panelDefinition - 0.5
        : TYPOGRAPHY.panelDefinition;
  const textDirection = rtl ? "rtl" : "ltr";
  const textAlign = rtl ? "right" : "left";

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        gap: 7,
        minHeight: 0,
        overflow: "hidden",
        direction: textDirection,
      }}
    >
      <div
        style={{
          fontSize: TYPOGRAPHY.panelTitle,
          lineHeight: rtl ? 1.24 : 1.14,
          fontWeight: 800,
          color: NAVY,
          letterSpacing: rtl ? 0 : -0.2,
          textAlign,
        }}
      >
        {cleanText(card.title)}
      </div>
      <div>
        <SectionLabel rtl={rtl}>{t.definition}</SectionLabel>
        <div
          style={{
            fontSize: definitionFont,
            lineHeight: rtl ? 1.45 : 1.32,
            color: "#1e293b",
            fontWeight: 600,
            display: "-webkit-box",
            WebkitLineClamp: 4,
            WebkitBoxOrient: "vertical",
            overflow: "hidden",
            textAlign,
          }}
        >
          {definition}
        </div>
      </div>

      {formula ? (
        <div
          style={{
            background: "#eef6f4",
            border: "1px solid rgba(15,118,110,0.22)",
            borderRadius: 7,
            padding: "5px 9px",
            fontFamily: EQUATION_FONT_STACK,
            fontSize: 15,
            color: "#0f4c46",
            fontWeight: 700,
            lineHeight: 1.24,
            overflow: "hidden",
            direction: "ltr",
            textAlign: "left",
          }}
        >
          {formula}
        </div>
      ) : null}

      <div>
        <SectionLabel rtl={rtl}>{t.keyTakeaway}</SectionLabel>
        <div
          style={{
            background: "#fff7ed",
            border: "1px solid #fdba74",
            borderRadius: 8,
            padding: "9px 11px",
            fontSize: TYPOGRAPHY.takeaway,
            lineHeight: rtl ? 1.45 : 1.34,
            color: "#7c2d12",
            fontWeight: 800,
            display: "-webkit-box",
            WebkitLineClamp: 4,
            WebkitBoxOrient: "vertical",
            overflow: "hidden",
            textAlign,
          }}
        >
          {takeaway}
        </div>
      </div>

      <div>
        <SectionLabel rtl={rtl}>{t.howItWorks}</SectionLabel>
        <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          {steps.slice(0, 4).map((step, index) => (
            <div
              key={`${index}-${step.slice(0, 18)}`}
              style={{
                display: "flex",
                flexDirection: rtl ? "row-reverse" : "row",
                gap: 7,
                alignItems: "flex-start",
                fontSize: TYPOGRAPHY.panelBody,
                lineHeight: rtl ? 1.42 : 1.3,
                color: SLATE,
              }}
            >
              <span
                style={{
                  flex: "0 0 auto",
                  width: 17,
                  height: 17,
                  borderRadius: 99,
                  background: "#ccfbf1",
                  color: TEAL,
                  fontSize: 11,
                  fontWeight: 800,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  marginTop: 1,
                }}
              >
                {index + 1}
              </span>
              <span
                style={{
                  display: "-webkit-box",
                  WebkitLineClamp: 2,
                  WebkitBoxOrient: "vertical",
                  overflow: "hidden",
                  textAlign,
                }}
              >
                {step}
              </span>
            </div>
          ))}
        </div>
      </div>

      {terms.length ? (
        <div>
          <SectionLabel rtl={rtl}>{t.keyTerms}</SectionLabel>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
            {terms.slice(0, 4).map((term) => (
              <span
                key={term}
                style={{
                  fontSize: TYPOGRAPHY.keyTerm,
                  lineHeight: 1.2,
                  color: "#0f4c46",
                  background: "#ecfdf5",
                  border: "1px solid #99f6e4",
                  borderRadius: 5,
                  padding: "3px 6px",
                  maxWidth: "100%",
                  overflow: "hidden",
                  textOverflow: "clip",
                  whiteSpace: "normal",
                  direction: textDirection,
                  textAlign,
                }}
              >
                {term}
              </span>
            ))}
          </div>
        </div>
      ) : null}

      {relationship ? (
        <div
          style={{
            fontSize: TYPOGRAPHY.panelBodySmall,
            lineHeight: rtl ? 1.4 : 1.3,
            color: SLATE,
            textAlign,
          }}
        >
          <span style={{ fontWeight: 800, color: TEAL }}>{t.relationship}: </span>
          <span
            style={{
              display: "-webkit-box",
              WebkitLineClamp: 2,
              WebkitBoxOrient: "vertical",
              overflow: "hidden",
            }}
          >
            {relationship}
          </span>
        </div>
      ) : null}

      {example ? (
        <div
          style={{
            fontSize: TYPOGRAPHY.panelBodySmall,
            lineHeight: rtl ? 1.4 : 1.3,
            color: "#334155",
            background: "#f8fafc",
            borderLeft: rtl ? "none" : `3px solid #94a3b8`,
            borderRight: rtl ? `3px solid #94a3b8` : "none",
            borderRadius: 4,
            padding: "4px 7px",
            display: "-webkit-box",
            WebkitLineClamp: 2,
            WebkitBoxOrient: "vertical",
            overflow: "hidden",
            textAlign,
          }}
        >
          <span style={{ fontWeight: 800, color: SLATE }}>{t.example}: </span>
          {example}
        </div>
      ) : null}

      {why ? (
        <div>
          <SectionLabel rtl={rtl}>{t.whyItMatters}</SectionLabel>
          <div
            style={{
              fontSize: TYPOGRAPHY.panelBodySmall,
              lineHeight: rtl ? 1.38 : 1.3,
              color: "#64748b",
              fontStyle: "italic",
              display: "-webkit-box",
              WebkitLineClamp: 2,
              WebkitBoxOrient: "vertical",
              overflow: "hidden",
              textAlign,
            }}
          >
            {why}
          </div>
        </div>
      ) : null}
    </div>
  );
};

const FallbackBody: React.FC<{
  keyPoint?: KeyPoint;
  objective: string;
  item?: VisualItem;
  language: string;
  t: UiText;
}> = ({ keyPoint, objective, item, language, t }) => {
  const rtl = isRtlLanguage(language);
  const summary = keyPoint?.text ? cleanText(keyPoint.text) : cleanText(objective);
  const exactText = exactTextFor(item?.exactText ?? []);
  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        gap: 10,
        overflow: "hidden",
        direction: rtl ? "rtl" : "ltr",
        textAlign: rtl ? "right" : "left",
      }}
    >
      <div
        style={{
          fontSize: 20,
          lineHeight: rtl ? 1.4 : 1.3,
          color: "#1e293b",
          fontWeight: 700,
        }}
      >
        {summary}
      </div>
      {exactText.length ? (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
          {exactText.map((text) => (
            <span
              key={text}
              style={{
                fontFamily: rtl ? fontForLanguage(language) : "'Segoe Print', 'Comic Sans MS', cursive",
                fontSize: 13,
                color: NAVY,
                background: "#fff7cc",
                border: "1px solid #fde68a",
                borderRadius: 6,
                padding: "4px 7px",
              }}
            >
              {text}
            </span>
          ))}
        </div>
      ) : null}
      <div
        style={{
          fontSize: 12,
          lineHeight: rtl ? 1.4 : 1.3,
          color: "#64748b",
        }}
      >
        {t.watchIllustration}
      </div>
    </div>
  );
};

export const VisualPanel: React.FC<{
  explanations?: ExplanationCard[];
  activeSegmentId?: string;
  activeSegmentStartFrame?: number;
  items: VisualItem[];
  keyPoint?: KeyPoint;
  objective: string;
  mainConcept?: string | null;
  frame: number;
  language: string;
}> = ({
  explanations,
  activeSegmentId,
  activeSegmentStartFrame,
  items,
  keyPoint,
  objective,
  mainConcept,
  frame,
  language,
}) => {
  const rtl = isRtlLanguage(language);
  const t = uiText(language);
  const textDirection = rtl ? "rtl" : "ltr";
  const textAlign = rtl ? "right" : "left";
  const cards = explanations ?? [];
  const card =
    cards.find((candidate) => candidate.segmentIds.includes(activeSegmentId ?? "")) ??
    cards[0];
  const item = items[0];
  const start = Math.max(0, activeSegmentStartFrame ?? 16);
  const opacity = interpolate(frame, [start, start + 8], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const translate = interpolate(frame, [start, start + 10], [7, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <div
      style={{
        flex: "1 1 0",
        minWidth: 430,
        maxWidth: 660,
        background: "rgba(255,255,255,0.76)",
        border: "1px solid rgba(15,23,42,0.12)",
        borderRadius: 20,
        boxShadow: "0 16px 40px rgba(15,23,42,0.10)",
        padding: "16px 18px 14px",
        display: "flex",
        flexDirection: "column",
        gap: 9,
        opacity,
        transform: `translateY(${translate}px)`,
        overflow: "hidden",
        direction: textDirection,
        fontFamily: fontForLanguage(language),
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 12,
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 8,
            fontSize: TYPOGRAPHY.panelHeading,
            fontWeight: 800,
            letterSpacing: rtl ? 0 : 2,
            color: TEAL,
            textTransform: rtl ? "none" : "uppercase",
          }}
        >
          <span
            style={{
              display: "inline-block",
              width: 9,
              height: 9,
              borderRadius: 99,
              background: TEAL,
              boxShadow: `0 0 12px ${TEAL}`,
            }}
          />
          {t.keyIdea}
        </div>
        <div
          style={{
            fontSize: 10.5,
            fontWeight: 700,
            letterSpacing: rtl ? 0 : 1.2,
            color: "#64748b",
            textTransform: rtl ? "none" : "uppercase",
            textAlign,
          }}
        >
          {card
            ? t.synchronizedExplanation
            : item
              ? labelFor(item, t)
              : t.visualModel}
        </div>
      </div>

      <div
        style={{
          flex: 1,
          minHeight: 0,
          overflow: "hidden",
        }}
      >
        {card ? (
          <CardBody card={card} language={language} t={t} />
        ) : (
          <FallbackBody
            keyPoint={keyPoint}
            objective={objective}
            item={item}
            language={language}
            t={t}
          />
        )}
      </div>

      {mainConcept ? (
        <div
          style={{
            borderTop: "1px dashed rgba(15,23,42,0.16)",
            paddingTop: 6,
            display: "flex",
            gap: 7,
            alignItems: "flex-start",
            color: "#475569",
            fontSize: TYPOGRAPHY.pageFocus,
            lineHeight: rtl ? 1.4 : 1.28,
            textAlign,
          }}
        >
          <span
            style={{
              flex: "0 0 auto",
              fontSize: 9.5,
              fontWeight: 800,
              letterSpacing: rtl ? 0 : 1,
              color: "#94a3b8",
              textTransform: rtl ? "none" : "uppercase",
              paddingTop: 1,
            }}
          >
            {t.pageFocus}
          </span>
          <span
            style={{
              display: "-webkit-box",
              WebkitLineClamp: 2,
              WebkitBoxOrient: "vertical",
              overflow: "hidden",
              fontWeight: 600,
            }}
          >
            {cleanText(mainConcept)}
          </span>
        </div>
      ) : null}

      <div
        style={{
          borderTop: "1px dashed rgba(15,23,42,0.16)",
          paddingTop: 7,
          display: "flex",
          alignItems: "center",
          gap: 8,
          color: "#64748b",
          fontSize: TYPOGRAPHY.footer,
          lineHeight: 1.25,
        }}
      >
        <span
          style={{
            width: 22,
            height: 22,
            borderRadius: 7,
            background: "#fef3c7",
            color: AMBER,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontSize: 13,
            flex: "0 0 auto",
          }}
        >
          ✎
        </span>
        <span style={{ textAlign }}>{t.panelFollows}</span>
      </div>
    </div>
  );
};
