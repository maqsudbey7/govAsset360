import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { en, type Dictionary } from './en';
import { more } from './more';
import { ru } from './ru';
import { uz } from './uz';

export const LOCALES = { uz: 'O‘zbekcha', ru: 'Русский', en: 'English' } as const;
export type Locale = keyof typeof LOCALES;
type More = typeof more;
type Flat = Record<string, Record<string, string>>;

function merge(base: Dictionary, index: 0 | 1 | 2): Flat {
  const result: Flat = { ...(base as unknown as Flat) };
  for (const [section, entries] of Object.entries(more)) {
    result[section] = { ...result[section], ...Object.fromEntries(Object.entries(entries).map(([k, v]) => [k, (v as readonly string[])[index]])) };
  }
  return result;
}
const dictionaries: Record<Locale, Flat> = { en: merge(en, 0), uz: merge(uz, 1), ru: merge(ru, 2) };

export type MessageKey =
  | { [S in keyof Dictionary]: `${S}.${keyof Dictionary[S] & string}` }[keyof Dictionary]
  | { [S in keyof More]: `${S}.${keyof More[S] & string}` }[keyof More];
export type Translate = (key: MessageKey, values?: Record<string, string | number>) => string;

const Context = createContext<{ locale: Locale; setLocale: (l: Locale) => void; t: Translate } | null>(null);

function stored(): Locale {
  const value = localStorage.getItem('govasset.locale');
  return value && value in dictionaries ? (value as Locale) : 'uz';
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [locale, setLocale] = useState<Locale>(stored);
  useEffect(() => {
    localStorage.setItem('govasset.locale', locale);
    document.documentElement.lang = locale;
  }, [locale]);
  const value = useMemo(() => {
    const t: Translate = (key, values) => {
      // Permission codes contain dots, so split on the first one only.
      const dot = key.indexOf('.');
      const text = dictionaries[locale][key.slice(0, dot)]?.[key.slice(dot + 1)] ?? key;
      return text.replace(/\{(\w+)\}/g, (match, name: string) => String(values?.[name] ?? match));
    };
    return { locale, setLocale, t };
  }, [locale]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useI18n() {
  const value = useContext(Context);
  if (!value) throw new Error('I18nProvider is missing');
  return value;
}
