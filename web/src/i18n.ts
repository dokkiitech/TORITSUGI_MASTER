import { createContext, useContext } from 'react'

import en from '@/locales/en.json'
import ja from '@/locales/ja.json'

export type Messages = typeof en

export const LOCALES = {
  en: { name: 'English', messages: en },
  ja: { name: '日本語', messages: ja },
} satisfies Record<string, { name: string; messages: Messages }>

export type Lang = keyof typeof LOCALES
const LANGS = Object.keys(LOCALES) as Lang[]
const STORAGE_KEY = 'toritsugi.lang'

export const isLang = (value: unknown): value is Lang => LANGS.includes(value as Lang)

function readSavedLang() {
  try {
    return localStorage.getItem(STORAGE_KEY)
  } catch {
    return null
  }
}

export function initialLang(): Lang {
  const saved = readSavedLang()
  if (isLang(saved)) return saved
  for (const tag of navigator.languages ?? [navigator.language]) {
    const base = tag.toLowerCase().split('-')[0]
    if (isLang(base)) return base
  }
  return 'en'
}

export const languageOptions = LANGS.map((value) => ({ value, label: LOCALES[value].name }))

export function saveLang(lang: Lang) {
  try {
    localStorage.setItem(STORAGE_KEY, lang)
  } catch {
    return
  }
}

export function format(template: string, values: Record<string, string | number>) {
  return template.replace(/\{(\w+)\}/g, (whole, key: string) => (key in values ? String(values[key]) : whole))
}

export const I18n = createContext<{ t: Messages; lang: Lang; setLang: (lang: Lang) => void }>({
  t: en,
  lang: 'en',
  setLang: () => {},
})

export const useI18n = () => useContext(I18n)
