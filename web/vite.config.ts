import fs from 'node:fs'
import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import license from 'rollup-plugin-license'
import { defineConfig } from 'vite'

const rule = '-'.repeat(72)

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    license({
      thirdParty: {
        includePrivate: false,
        output: {
          file: path.resolve(__dirname, 'dist/THIRD_PARTY_LICENSES.txt'),
          template: (dependencies) =>
            [
              'Toritsugi Master: third-party software in this web UI',
              fs.readFileSync(path.resolve(__dirname, 'licenses/vendored.txt'), 'utf8').trim(),
              ...dependencies.map((d) =>
                [`${d.name} ${d.version}`, d.license ? `License: ${d.license}` : '', d.homepage ?? '', '', (d.licenseText ?? '').trim()]
                  .filter((line, i) => i === 3 || line !== '')
                  .join('\n'),
              ),
              [
                'Tailwind CSS (the generated stylesheet)',
                'License: MIT',
                'https://tailwindcss.com',
                '',
                fs.readFileSync(path.resolve(__dirname, 'node_modules/tailwindcss/LICENSE'), 'utf8').trim(),
              ].join('\n'),
            ].join(`\n\n${rule}\n\n`) + '\n',
        },
      },
    }),
  ],
  base: './',
  resolve: { alias: { '@': path.resolve(__dirname, './src') } },
})
