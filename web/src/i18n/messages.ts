// UI strings (DESIGN 9.2 7b). zh.json is the source; en.json must have the same
// keys. The idol's own text is never passed through here: it is never translated.
import en from "./en.json";
import zh from "./zh.json";
import type { Lang } from "../display/settings";

export type MessageKey = keyof typeof zh;
export type Messages = Record<MessageKey, string>;
export type Params = Record<string, string | number>;

// A key missing from en.json fails the type check here.
const EN: Messages = en;

export const MESSAGES: Record<Lang, Messages> = { zh, en: EN };

/** Replace each `{name}` with its parameter; a missing parameter is an error. */
export function format(template: string, params: Params = {}): string {
  let out = "";
  let rest = template;
  for (;;) {
    const open = rest.indexOf("{");
    if (open < 0) {
      return out + rest;
    }
    const close = rest.indexOf("}", open);
    if (close < 0) {
      throw new Error(`unclosed placeholder in: ${template}`);
    }
    const name = rest.slice(open + 1, close);
    const value = params[name];
    if (value === undefined) {
      throw new Error(`missing parameter {${name}} for: ${template}`);
    }
    out += rest.slice(0, open) + String(value);
    rest = rest.slice(close + 1);
  }
}

export function placeholders(template: string): string[] {
  const names: string[] = [];
  let rest = template;
  for (;;) {
    const open = rest.indexOf("{");
    const close = rest.indexOf("}", open);
    if (open < 0 || close < 0) {
      return names.sort();
    }
    names.push(rest.slice(open + 1, close));
    rest = rest.slice(close + 1);
  }
}

export function translate(lang: Lang, key: MessageKey, params?: Params): string {
  return format(MESSAGES[lang][key], params);
}
