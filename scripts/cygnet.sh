#!/usr/bin/env bash
#
# cygnet.sh - Build the Cygnet search site for cow
#
# Usage: bash scripts/cygnet.sh [--rebuild]
#   --rebuild   Wipe the Cygnet work directory first
#
# Needs a clone of omwn/cygnet next to this repository.  The wordnets are
# listed in etc/wordnets.toml: after a release, point it at the new archive.
#
# Produces:
#   docs/search/index.html, relations.json, local.json, cygnet-commit.txt
#                                    the web UI (committed)
#   docs/search/data/, summaries/    the static data the page reads (ignored)
#   build/release/search-data.tar, search-summaries.tar.gz
#       the same static data, to attach to the GitHub release:
#       .github/workflows/pages.yml unpacks them into docs/search/
#   build/release/cow-cygnet.db.gz, cow-provenance.db.gz
#       the databases, for Python users, also to attach to the release:
#       the page does not load them, its About tab links to them
#
# Set SITE_DIR to write the site somewhere else.
# Serve the result with: bash ../cygnet/run.sh docs/search

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
CYGNET_DIR="$PROJECT_DIR/../cygnet"
CYGNET_WORK="$PROJECT_DIR/build/cygnet-work"
SITE_DIR="${SITE_DIR:-$PROJECT_DIR/docs/search}"
RELEASE_DIR="$PROJECT_DIR/build/release"

if [[ $# -gt 1 || ( $# -eq 1 && "$1" != "--rebuild" ) ]]; then
    echo "Usage: bash scripts/cygnet.sh [--rebuild]" >&2
    exit 1
fi
if [[ ! -f "$CYGNET_DIR/build.sh" ]]; then
    echo "Error: no Cygnet checkout at $CYGNET_DIR" >&2
    exit 1
fi
CYGNET_DIR="$(cd "$CYGNET_DIR" && pwd)"

if [[ "${1:-}" == "--rebuild" ]]; then
    echo "Cleaning the Cygnet work directory"
    rm -rf "$CYGNET_WORK"
fi

mkdir -p "$CYGNET_WORK/bin/raw_wns"
cp "$PROJECT_DIR/etc/wordnets.toml" "$CYGNET_WORK/wordnets.toml"

bash "$CYGNET_DIR/build.sh" --work-dir "$CYGNET_WORK"

echo "Copying the site to $SITE_DIR"
mkdir -p "$SITE_DIR"
cp "$CYGNET_DIR/web/index.html"     "$SITE_DIR/"
cp "$CYGNET_DIR/web/relations.json" "$SITE_DIR/"
cp "$PROJECT_DIR/etc/local.json"    "$SITE_DIR/"
# The Cygnet commit the page and the data are from: pages.yml compiles the
# page with that commit's scripts/compile_page.py.
git -C "$CYGNET_DIR" rev-parse HEAD > "$SITE_DIR/cygnet-commit.txt"
rm -rf "$SITE_DIR/summaries" "$SITE_DIR/data"
cp -r "$CYGNET_WORK/web/summaries"  "$SITE_DIR/summaries"
cp -r "$CYGNET_WORK/web/data"       "$SITE_DIR/data"

echo "Packaging the static data in $RELEASE_DIR"
mkdir -p "$RELEASE_DIR"
tar -czf "$RELEASE_DIR/search-summaries.tar.gz" -C "$CYGNET_WORK/web" summaries
# Only the files the manifest names, so nothing from an earlier build is
# shipped.  Not compressed again: the packs already are.
python3 "$CYGNET_DIR/scripts/data_files.py" "$CYGNET_WORK/web/data" \
    | tar -cf "$RELEASE_DIR/search-data.tar" -C "$CYGNET_WORK/web" -T -

# The databases, for Python users: the About tab links to them on the release
# (the urls in etc/local.json name the release).
cp "$CYGNET_WORK/web/cygnet.db.gz"     "$RELEASE_DIR/cow-cygnet.db.gz"
cp "$CYGNET_WORK/web/provenance.db.gz" "$RELEASE_DIR/cow-provenance.db.gz"

echo "Done: serve it with 'bash $CYGNET_DIR/run.sh $SITE_DIR'"
