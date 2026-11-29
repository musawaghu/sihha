#!/usr/bin/env bash
# Build the site and deploy the finished files to Vercel.
#
#   vercel login          # once, interactively -- this script will not do it
#   frontend/deploy.sh
#
# A push to GitHub also deploys, through vercel.json at the repository root;
# this script ships a local build without one. The demo data is produced by
# the pipeline -- it needs Python, the code index and a GPU, none of which
# exist in a Vercel build container -- so scripts/export_demo_data.py runs
# locally and preview.json and cohort.json are committed for Git builds.
#
# VITE_WAITLIST_ENDPOINT is read at build time and baked into the bundle, so
# it has to be present wherever the build runs: frontend/.env here, the
# Vercel project's environment for a Git-triggered build.
#
# The finished files are copied OUT of the repository before deploying. The
# Vercel CLI resolves its project root by walking up to the git root, so
# `cd dist && vercel deploy` uploaded the entire repository, ran a build at
# that root, produced nothing, and served 404 on every path. Staging outside
# the working tree removes the ambiguity: what is in the folder is what gets
# deployed.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
STAGE="${TMPDIR:-/tmp}/sihha-deploy"
cd "$HERE"

npm run build

# demo.json, which the unlinked dashboard reads, is generated locally and never
# committed (see .gitignore), so a Git build doesn't have it. Leave it out here
# too, so a local deploy matches. The landing page's own example lives in
# preview.json and the scored admissions in cohort.json; both stay.
rm -f dist/demo.json

rm -rf "$STAGE"
mkdir -p "$STAGE"
cp -r dist/. "$STAGE"/

cd "$STAGE"
vercel link --yes --project "${PROJECT:-sihha}"
vercel deploy --prod --yes
