import { en, type Dict, type MessageKey } from "./en";
import { tr } from "./tr";
import type { Language } from "../bridge/types";

export type { MessageKey } from "./en";

const catalogues: Record<Language, Dict> = { en, tr };

export function translate(
  language: Language,
  key: MessageKey,
  vars?: Record<string, string | number>,
): string {
  let text: string = catalogues[language][key] ?? en[key];
  if (vars) {
    for (const [name, value] of Object.entries(vars)) text = text.replaceAll(`{${name}}`, String(value));
  }
  return text;
}

/** Look up a message that may not exist (service codes). Returns null if the catalogue has no entry. */
export function maybeTranslate(
  language: Language,
  key: string,
  vars?: Record<string, string | number>,
): string | null {
  return key in en ? translate(language, key as MessageKey, vars) : null;
}

export function localeOf(language: Language): string {
  return language === "tr" ? "tr-TR" : "en-US";
}
