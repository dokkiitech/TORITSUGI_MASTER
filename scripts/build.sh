#!/bin/sh
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
VERSION=${VERSION:-dev}
case "$VERSION" in
  dev | [0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9] | [0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9].[0-9]*) ;;
  *) echo "VERSION must be YYYYMMDD or YYYYMMDD.N (got $VERSION)" >&2; exit 1 ;;
esac
OUT="$ROOT/build"
PACKAGE="$OUT/package"

cd "$ROOT/web"
npm ci
npm run build

rm -rf "$OUT"
mkdir -p "$PACKAGE"
cp -R "$ROOT/toritsugi" "$PACKAGE/toritsugi"
cp -R "$ROOT/web/dist" "$PACKAGE/static"
cp -R "$ROOT/emails" "$PACKAGE/emails"
find "$PACKAGE" -name __pycache__ -type d -prune -exec rm -rf {} +
printf '__version__ = "%s"\n' "$VERSION" > "$PACKAGE/toritsugi/__init__.py"

ZIP="$OUT/toritsugi-$VERSION.zip"
(cd "$PACKAGE" && zip -qrX "$ZIP" .)
SUM=$(shasum -a 256 "$ZIP" | cut -d' ' -f1)
echo "$SUM  toritsugi-$VERSION.zip" > "$ZIP.sha256"
CODE_URL=${CODE_URL:-"https://github.com/dokkiitech/TORITSUGI_MASTER/releases/download/v$VERSION/toritsugi-$VERSION.zip"}
TEMPLATES_URL=${TEMPLATES_URL:-"https://toritsugi-master-templates.s3.ap-northeast-1.amazonaws.com"}
python3 "$ROOT/scripts/render_template.py" --version "$VERSION" --code-url "$CODE_URL" --code-sha256 "$SUM" --templates-url "$TEMPLATES_URL" --out "$OUT/template.yaml"
echo "$ZIP"
echo "sha256: $SUM"
echo "$OUT/template.yaml (code: $CODE_URL)"
