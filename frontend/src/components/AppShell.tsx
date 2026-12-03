import React from "react";
import { useLanguage } from "../i18n";
import { navigate } from "../router";
import { BookIcon, GlobeIcon } from "./Icons";

export const AppShell: React.FC<{
  children: React.ReactNode;
  backendState: "checking" | "online" | "offline";
  active?: "library" | "workspace";
}> = ({ children, backendState, active = "library" }) => {
  const { language, setLanguage, t } = useLanguage();
  const toggleLanguage = () => setLanguage(language === "en" ? "ar" : "en");
  const statusText =
    backendState === "online"
      ? t("navApiOnline")
      : backendState === "offline"
        ? t("navApiOffline")
        : t("navApiChecking");

  return (
    <div className="app-shell">
      <header className="topbar">
        <button className="brand" onClick={() => navigate("/")} aria-label={t("brand")}>
          <span className="brand-mark" aria-hidden="true">
            <span />
            <span />
            <span />
          </span>
          <span className="brand-copy">
            <strong>{t("brand")}</strong>
            <small>{t("brandSubtitle")}</small>
          </span>
        </button>

        <nav className="topnav" aria-label="Primary">
          <button
            className={`nav-link ${active === "library" ? "is-active" : ""}`}
            onClick={() => navigate("/")}
            aria-label={t("navLibrary")}
          >
            <BookIcon size={17} />
            <span>{t("navLibrary")}</span>
          </button>
          <span className={`backend-status status-${backendState}`}>
            <span className="status-dot" />
            {statusText}
          </span>
          <button
            className="language-button"
            onClick={toggleLanguage}
            aria-label={t("switchLanguage")}
            title={t("switchLanguage")}
          >
            <GlobeIcon size={17} />
            <span>{t("switchLanguage")}</span>
          </button>
        </nav>
      </header>
      <main>{children}</main>
      <footer className="site-footer">
        <span>{t("brand")}</span>
        <span>{t("groundedNotice")}</span>
      </footer>
    </div>
  );
};
