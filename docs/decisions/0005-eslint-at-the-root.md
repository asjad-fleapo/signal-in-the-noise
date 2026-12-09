# 0005: ESLint runs from the repo root

**Status:** Accepted

**Context.** `apps/web` builds with the native TypeScript 7 compiler for speed, but typescript-eslint's type-aware rules need the TypeScript JavaScript API, which TypeScript 7 no longer ships.

**Decision.** ESLint, Prettier and TypeScript 6 (for typescript-eslint only) are dev dependencies of the root `package.json`, with the config in `eslint.config.js` at the root. `apps/web` keeps TypeScript 7 for `tsc -b` and the build.

**Consequences.**
- `npm run lint:web` (root) is the one way to lint the web app; `apps/web`'s own `lint` script forwards to it.
- The two TypeScript versions read the same `apps/web/tsconfig.json`, so it must stay compatible with both.
