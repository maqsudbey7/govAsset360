import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { en, type Dictionary } from './en';
import { ru } from './ru';
import { uz } from './uz';

export const LOCALES = { uz: 'O‘zbekcha', ru: 'Русский', en: 'English' } as const;
export type Locale = keyof typeof LOCALES;
const dictionaries: Record<Locale, Dictionary> = { uz, ru, en };

type Section = keyof Dictionary;
export type MessageKey = { [S in Section]: `${S}.${keyof Dictionary[S] & string}` }[Section];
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
      const section = dictionaries[locale][key.slice(0, dot) as Section] as Record<string, string>;
      const text = section[key.slice(dot + 1)] ?? key;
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
