---
title: esbuild
kind: tool
date: 2026-12-07
summary: A very fast bundler; turns DeskDeck's TypeScript panel into one small app.js for the phone's browser
---
## What it is
esbuild is a JavaScript and TypeScript bundler written in Go. It follows `import`s from an entry file, strips types, and writes one browser-ready file. It runs at build time on the PC; the phone only ever downloads the result.

## Why we picked it
The panel is a handful of TypeScript modules with no framework, so it needs a bundler and nothing more. Vite would add a dev server and plugin system the project doesn't use; webpack needs configuration; plain `tsc` emits many files instead of one bundle. esbuild is one dependency, one command, and builds in milliseconds. The cost: esbuild does not type-check, so `tsc -p panel/tsconfig.json` runs separately.

## How it works here
- `npm run build`: `esbuild panel/src/main.ts --bundle --format=esm --target=chrome90,safari15 --sourcemap --minify --outfile=panel/static/app.js`
- `npm run dev:panel` runs the same with `--watch` while editing
- The agent serves `panel/static/app.js` on each request (no caching), so a rebuild plus a phone reload shows the change
- `app.js` is in `.gitignore`; it's an output, not source

## What bit us
- npm 11 didn't run esbuild's `postinstall` script (it was not allow-listed), but the platform package `@esbuild/linux-x64` was installed anyway, and `npx esbuild --version` confirmed the binary worked.

## Say it in an interview
The phone panel is vanilla TypeScript, bundled by esbuild into a single 19 KB file the agent serves. I picked esbuild because the project needed only bundling, not a framework or dev server, and it builds in a few milliseconds. Type checking is a separate `tsc --noEmit` step, because esbuild only strips types.

## What interviewers ask
**Q: What does a bundler actually do?**
It starts at an entry file, follows every import, and combines the modules into one or a few files the browser can load in one request, usually also minifying and adding source maps.

**Q: Why is esbuild so much faster than older bundlers?**
It is written in Go and compiled to native code, does its work in parallel, and avoids repeated passes over the code. Older tools ran in JavaScript and chained many plugins.

**Q: What does esbuild not do?**
It doesn't type-check TypeScript, and it supports only some type-system-dependent features. Pair it with `tsc --noEmit`.

## Go deeper
- esbuild documentation: https://esbuild.github.io/
- esbuild FAQ, why is esbuild fast: https://esbuild.github.io/faq/#why-is-esbuild-fast
