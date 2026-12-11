# Third-party notices

Toritsugi Master is released under the [MIT License](LICENSE). It includes or bundles the third-party software below, each under its own license. The full text of the MIT License is the same for every MIT entry, apart from the copyright line, and is reproduced once at the end of this file. The Apache License 2.0 is in [LICENSES/Apache-2.0.txt](LICENSES/Apache-2.0.txt).

The deployed web UI carries the same notices for everything in its JavaScript bundle at `THIRD_PARTY_LICENSES.txt`, generated at build time and linked from Settings.

## Included in this repository

### Liquid Glass UI

`web/src/components/liquid-glass/` is copied unchanged from [Liquid Glass UI](https://github.com/bilalgursen/liquid-glass) (https://liquidglass.onemorethink.dev).

- License: MIT
- Copyright (c) 2026 Bilal Abdullah Gürşen

Liquid Glass UI is built on the following works, as its source comments credit:

| Work | Used for | License | Copyright |
| --- | --- | --- | --- |
| [Glisse](https://github.com/0kzh/glisse) | The bezel bend, tint and frost of the glass | MIT | Copyright (c) 2026 Kelvin Zhang |
| [Liquid Glass Studio](https://github.com/iyinchao/liquid-glass-studio) | Glass that melts into its neighbours | MIT | Copyright (c) 2024 Charles Yin |
| [liquid-glass](https://github.com/Glass-HQ/liquid-glass) by Glass HQ | The pointer light, the pull and the menu's opening | MIT | Copyright (c) 2026 Glass HQ |
| [Distortion Waves](https://libraries.dev/waves) ([source](https://github.com/Jakubantalik/Libraries.dev)) | The page sweep's wave | MIT | Copyright (c) 2026 Jakub Antalik |
| [glimm](https://glimm.dev) by Noman Ijaz | The page sweep, lean and ripple | MIT, as stated on glimm.dev | No copyright line published |
| [Lué Studio](https://lue.studio/contact) | The text field's shake and error pill | Not stated | Credited by Liquid Glass UI |
| Arc UI's Date reel | The date reel's motion, measured and rebuilt | No code taken | — |
| Emil Kowalski | The timings of the "quick" tempo | No code taken | — |

## Bundled into the web UI from npm

| Package | License | Copyright |
| --- | --- | --- |
| [react](https://github.com/facebook/react), [react-dom](https://github.com/facebook/react), scheduler | MIT | Copyright (c) Meta Platforms, Inc. and affiliates. |
| [@ui-sdk/core](https://www.npmjs.com/package/@ui-sdk/core), [@ui-sdk/react](https://www.npmjs.com/package/@ui-sdk/react) | Apache-2.0 | Copyright 2026 Vercel, Inc. |
| [@hugeicons/core-free-icons](https://hugeicons.com), [@hugeicons/react](https://hugeicons.com) | MIT | Copyright (c) 2025 Hugeicons |
| [Tailwind CSS](https://tailwindcss.com) (the generated stylesheet) | MIT | Copyright (c) Tailwind Labs, Inc. |

`@ui-sdk/core` and `@ui-sdk/react` ship no NOTICE file. They are used as published, without modification.

## Not bundled

The sync engine uses only the Python standard library. On AWS Lambda it also uses boto3, which the Lambda runtime provides (Apache-2.0, Copyright Amazon.com, Inc. or its affiliates).

## MIT License

```
MIT License

Copyright (c) <year> <copyright holders>

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
