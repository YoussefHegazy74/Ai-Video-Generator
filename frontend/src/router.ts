import { useEffect, useState } from "react";

export type Route =
  | { name: "library" }
  | { name: "workspace"; documentId: string };

const EVENT = "lumina:navigate";

export function parseRoute(pathname: string): Route {
  const match = pathname.match(/^\/documents\/([^/]+)\/?$/);
  if (match) {
    return { name: "workspace", documentId: decodeURIComponent(match[1]) };
  }
  return { name: "library" };
}

export function navigate(path: string): void {
  if (window.location.pathname === path) return;
  window.history.pushState({}, "", path);
  window.dispatchEvent(new Event(EVENT));
  window.scrollTo({ top: 0, behavior: "smooth" });
}

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(() => parseRoute(window.location.pathname));
  useEffect(() => {
    const update = () => setRoute(parseRoute(window.location.pathname));
    window.addEventListener("popstate", update);
    window.addEventListener(EVENT, update);
    return () => {
      window.removeEventListener("popstate", update);
      window.removeEventListener(EVENT, update);
    };
  }, []);
  return route;
}

export function conversationFromUrl(): string | null {
  return new URLSearchParams(window.location.search).get("conversation");
}

export function videoFromUrl(): string | null {
  return new URLSearchParams(window.location.search).get("video");
}

export function setConversationInUrl(conversationId: string | null): void {
  const url = new URL(window.location.href);
  if (conversationId) url.searchParams.set("conversation", conversationId);
  else url.searchParams.delete("conversation");
  window.history.replaceState({}, "", url.toString());
}
