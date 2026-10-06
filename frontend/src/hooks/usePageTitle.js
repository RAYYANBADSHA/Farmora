import { useEffect } from "react";

const SITE = "Farmora";
const DEFAULT_DESCRIPTION =
  "Buy and sell cows, buffaloes, goats, sheep and camels across Pakistan — verified sellers, live auctions and online vet consultations.";

function setMeta(selector, attribute, value) {
  const tag = document.head.querySelector(selector);
  if (tag) tag.setAttribute(attribute, value);
}

/**
 * Per-page <title> and description. Browser tabs, history, bookmarks and
 * search results all show these — one fixed title for the whole site made
 * every page look the same.
 */
export function usePageTitle(title, description) {
  useEffect(() => {
    const fullTitle = title ? `${title} · ${SITE}` : `${SITE} — Livestock Marketplace for Pakistan`;
    document.title = fullTitle;
    setMeta('meta[name="description"]', "content", description || DEFAULT_DESCRIPTION);
    setMeta('meta[property="og:title"]', "content", fullTitle);
    setMeta('meta[property="og:description"]', "content", description || DEFAULT_DESCRIPTION);
  }, [title, description]);
}
