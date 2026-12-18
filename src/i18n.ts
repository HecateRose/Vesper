import labels from "./en.json";
import { Converter } from "opencc-js";
let language = "zh-CN";
let tw: ((value: string) => string) | undefined;
const cache = new Map<string, string>();
export function setLanguage(value: string) {
  language = value || "zh-CN";
  document.documentElement.lang = language;
}
export function tr(value: string) {
  if (!value || language === "zh-CN") return value;
  if (language === "en")
    return Object.prototype.hasOwnProperty.call(labels, value)
      ? labels[value]
      : value;
  if (!tw) tw = Converter({ from: "cn", to: "tw" });
  if (!cache.has(value)) {
    if (cache.size > 650) cache.clear();
    cache.set(value, tw(value));
  }
  return cache.get(value)!;
}
