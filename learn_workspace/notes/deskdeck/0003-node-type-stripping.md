---
title: Node.js type stripping (TypeScript without a build step)
kind: tool
date: 2026-12-07
summary: Node runs .ts files directly by erasing the types; DeskDeck's agent and tests run with no compile step
---
## What it is
Since Node 22.18 and 23.6, Node can run TypeScript files directly. It removes the type annotations and runs what is left as JavaScript. It does not type-check and it ignores `tsconfig.json`, so a separate `tsc` run still does the checking.

## Why we picked it
The agent changes often and runs from WSL on Windows' Node, so a compile step would mean an extra build output to keep in sync. With type stripping, `node agent/main.ts` just runs. The alternatives were `tsc` to a `dist/` folder (one more step, stale-build bugs) or `tsx`/`ts-node` (another dependency). The cost: only "erasable" TypeScript is allowed, so no `enum`, no namespaces with code, no constructor parameter properties.

## How it works here
- `tsconfig.json` sets `erasableSyntaxOnly`, `verbatimModuleSyntax`, `allowImportingTsExtensions` and `noEmit`, so `tsc` flags anything Node couldn't strip
- Imports use the real file extension: `import { Hub } from "./hub.ts"`
- `npm run typecheck` runs `tsc` (TypeScript 7) for the agent and the panel; `npm test` runs `node --test "test/**/*.test.ts"` with no extra tooling
- The panel is TypeScript too, but browsers can't run it, so esbuild bundles it (`npm run build`)
- Classes assign fields in the constructor body, because parameter properties (`constructor(private x: number)`) are not erasable

## What bit us
- Nothing yet. One check worth repeating: `tsc` printed nothing, which looked suspicious, so I added a file with a deliberate type error; `tsc` caught it, and the file was removed.

## Say it in an interview
My agent is written in TypeScript but has no build step: Node 24 strips the types and runs the files directly. Type safety comes from running `tsc --noEmit` in the check script, with `erasableSyntaxOnly` so the compiler rejects anything Node can't strip, like enums. That kept the edit-run loop instant, which mattered because I iterate on it constantly.

## What interviewers ask
**Q: If Node runs TypeScript, why do you still need tsc?**
Node only erases types; it never checks them. A wrong type runs happily until it breaks at runtime, so `tsc --noEmit` is still the safety net in CI or the check script.

**Q: Why are enums not allowed?**
An enum creates a real object at runtime, so removing it would change the program. Type stripping only deletes text that has no runtime meaning. A `const` object with `as const` gives the same result.

**Q: When would you still use a real build step?**
For browsers (they can't run TypeScript), for older Node versions, or when you need decorators, path aliases or down-levelling.

## Go deeper
- Node.js, Modules: TypeScript: https://nodejs.org/api/typescript.html
- TypeScript, erasableSyntaxOnly: https://www.typescriptlang.org/tsconfig/#erasableSyntaxOnly
