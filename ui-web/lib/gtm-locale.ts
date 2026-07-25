"use client";

import { useEffect, useState } from "react";

export type GtmLocale = "en" | "zh";

const STORAGE_KEY = "raven-gtm-locale";

export function useGtmLocale(): [GtmLocale, () => void] {
  const [locale, setLocale] = useState<GtmLocale>("en");

  useEffect(() => {
    const timeout = window.setTimeout(() => {
      if (window.localStorage.getItem(STORAGE_KEY) === "zh") setLocale("zh");
    }, 0);
    return () => window.clearTimeout(timeout);
  }, []);

  const toggleLocale = () => {
    setLocale((current) => {
      const next = current === "en" ? "zh" : "en";
      window.localStorage.setItem(STORAGE_KEY, next);
      return next;
    });
  };

  return [locale, toggleLocale];
}
