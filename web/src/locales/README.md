# Translations

Each language is one JSON file here, named by its language code (`en.json`, `ja.json`).
`en.json` is the source: every other file has exactly the same keys.

## Adding a language

1. Copy `en.json` to `<code>.json` (for example `fr.json`) and translate the values. Keep the keys.
2. Register it in `src/i18n.ts`:

   ```ts
   import fr from '@/locales/fr.json'

   export const LOCALES = {
     en: { name: 'English', messages: en },
     ja: { name: '日本語', messages: ja },
     fr: { name: 'Français', messages: fr },
   } satisfies Record<string, { name: string; messages: Messages }>
   ```

3. Run `npm run build`. A missing key fails the type check.

## Placeholders

`{name}` in a value is filled in by the code, for example `"days": "{count} days"`.
Keep every placeholder of the English text in your translation; you may move it.
