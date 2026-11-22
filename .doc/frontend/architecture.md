# Frontend architecture

The console is a Next.js App Router app (React 19, MUI 7, TanStack Query 5), written in TypeScript and tested with
Vitest and Testing Library. Its folder layout follows lcs-template (one folder per component, a `ui-kit` of shared
building blocks). It is deliberately smaller: no i18n, no auth provider, no Storybook, no Zod forms. Charles runs
locally for one user, and the platform does the authentication.

## How it runs

- **Production:** `npm run build` makes a static export (`output: "export"` in `next.config.ts`). `make frontend-build`
  copies it into `backend/src/charles/static`, and `charles serve` serves it on the same origin as the API. There is
  no Node server, no server components and no proxy. The API authenticates the browser with the `charles_token`
  HttpOnly cookie, which the platform sets when it serves the page.
- **Development:** `npm run dev` runs `next dev --hostname 127.0.0.1`.
  - `next.config.ts` rewrites `/api/*` and `/charles-session` to the platform (`CHARLES_URL`, default
    `http://127.0.0.1:7777`).
  - `src/proxy.ts` checks `Host`, `Origin` and `Sec-Fetch-Site` before those rewrites (`lib/devProxy`), then forwards
    the platform's own origin.
  - `lib/api` calls `ensureDevSession()` once to get the cookie through `/charles-session`. It does it again after a
    401, since the platform may have restarted with a new token.
  - The security reasoning is in the README, under Security.

## Layout

```
frontend/src/
├── app/                     # routes: page.tsx (+ page.test.tsx), layout.tsx with Providers and Shell
│   ├── page.tsx             # Home: sessions strip, "Your call", inbox
│   ├── sessions/ agents/ prompts/ schedule/ settings/
├── components/<Name>/       # feature components, one folder each
│   ├── <Name>.tsx
│   ├── <Name>.test.tsx
│   └── index.ts             # export * from "./<Name>"
├── ui-kit/<Name>/           # shared building blocks, same shape; ui-kit/index.ts exports them all
├── lib/<name>/              # non-React logic, one folder each: <name>.ts, <name>.test.ts, index.ts
│   ├── api/                 # the API client and every wire type
│   ├── items/ inbox/        # how inbox items are labeled, grouped and filtered
│   ├── query/               # client-side search, filters, sorting, pagination (used by DataTable)
│   ├── format/ schedule/ urls/ theme/ devProxy/
├── test-utils/              # fixtures and helpers shared by tests (render, fetch mocks, factories)
└── proxy.ts                 # dev-only request guard (see above)
```

Rules:

- **Imports** go through the folders' `index.ts`: `@/components/InboxList`, `@/ui-kit`, `@/lib/api`. Never import
  `@/components/X/X` directly.
  - Inside `ui-kit`, components import each other relatively (`../SearchField`), not through the barrel, to avoid
    cycles.
- **`ui-kit`** holds what knows nothing about Charles' domain: `DataTable`, `SidePanel`, `FormDialog`, `FormPanel`,
  `ConfirmDialog`, `ConfirmDelete`, `SettingsCard`, `Section`, `Tiles`, `PageHeader`, `MarkdownView` and similar.
  - Pages compose these instead of raw MUI layouts, so lists, dialogs and cards look and behave the same everywhere.
  - A building block may take callbacks and render props. It never imports `@/lib/api` types, except
    `ConfirmDelete`, which runs a mutation and invalidates query keys it is given.
- **`components`** holds the domain features: inbox, sessions, agents, prompts, schedules, providers, proposals.
  They use `ui-kit`, `lib` and the API.
- **`lib`** holds no JSX, except `theme`. Pure functions there are the easiest thing to test: keep logic out of
  components when it can be a function.
- **`app/<route>/page.tsx`** stays thin: it reads URL state, runs the page's queries and composes components.

## Data

- **One client:** `lib/api/api.ts`.
  - `getJson` and `requestJson` add the cookie, send JSON, and turn an error response into an `ApiError` carrying the
    platform's `detail` message and `code`.
  - The `api` object lists every endpoint the console calls.
  - The wire types (`SessionOut`, `ItemOut`, `ProposalOut` and so on) live next to it and match the backend schemas
    in `backend/src/charles/interfaces/rest/<ctx>/schemas/` by hand. There is no OpenAPI codegen, so when an endpoint
    changes, change both.
- **Server state is TanStack Query.**
  - `components/Providers` creates the client: polling every 5 s, `staleTime` 2 s, one retry. Polling is cheap
    because every query reads the local SQLite, never an LLM. Queries that do not need polling turn it off
    (`refetchInterval: false`).
  - Query keys are short arrays named after the resource: `["inbox"]`, `["proposals"]`, `["agents"]`,
    `["prompts"]`, `["schedules"]`, `["providers"]`, `["workspace"]`, `["profile"]`, `["run-models", cli]`. Add a
    parameter as a second element.
  - Writes are `useMutation` calls that invalidate the keys they change, e.g. a schedule edit invalidates
    `["schedules"]` and an inbox action invalidates `["inbox"]`.
- **No global client store:**
  - **URL state:** what should survive a reload or be shareable, such as the open session, the selected prompt or a
    filter, lives in the query string (`lib/urls`, `useSearchParams` plus `router.replace`).
  - **Local state:** drafts and open panels are `useState` in the component that owns them.
  - **Browser storage:** only per-viewer conveniences, such as inbox filters and collapsed sections
    (`lib/inbox` `loadJson`/`saveJson`), always inside `try/catch`, and the page works without it.

## UI

- **Styling:** MUI with one theme (`lib/theme`) and the `sx` prop. There is no CSS file per component.
- **Light and dark:** both come from the theme. Brand icons follow the text color (`components/BrandIcon`).
- **Tables:** `ui-kit/DataTable` is the one list component: search, filters, sortable columns, 10 rows per page,
  pagination right-aligned, optional row click and row actions. A new list should use it rather than an MUI
  `Table`.
- **Detail views and forms:** they open on the right. Detail views use a `SidePanel`, with tabs and prev/next
  navigation. Forms use `FormPanel`, to create or edit (agents, prompts, schedules, starting a session); it asks before
  discarding unsaved changes. `FormDialog` is available for a short modal form, but no feature uses it yet.
- **Settings:** the Settings page is tabbed, and each tab is a grid of `SettingsCard`s with no extra title or
  description inside the tab.
- **Errors:** an API error shows its `ApiError.message` (the platform's `detail`) in an MUI `Alert` next to what
  failed, e.g. a refused delete inside `ConfirmDialog`.

## Tests

- **Layout:** every component, building block and lib has its own test file next to it. Routes may have
  `page.test.tsx`.
- **Style:** behavior-level tests with Testing Library (roles, labels, visible text), and no snapshots.
  - API calls are mocked at `fetch` (`test-utils/fetch.ts` `mockFetch`, or `vi.spyOn(globalThis, "fetch")`), and the
    test asserts the URL and body that were sent.
  - Components that use queries are rendered inside a fresh `QueryClient` (`test-utils/render.tsx` `wrap`).
  - Shared factories, such as items, sessions, agents, prompts, proposals and providers, live in `test-utils/`. A
    helper used by a single file stays in that file.
- **Coverage:** `vitest.config.ts` measures `src/components`, `src/ui-kit` and `src/lib`, with a line threshold of 90%.

## Adding something

- **A component:**
  1. Create `src/components/<Name>/` with `<Name>.tsx`, `<Name>.test.tsx` and `index.ts`.
  2. If it is generic and could serve another feature, put it in `src/ui-kit/<Name>/` and export it from
     `ui-kit/index.ts`.
- **An endpoint:**
  1. Add the wire type and the `api.<name>` call in `lib/api/api.ts`, and a test in `api.test.ts`.
  2. Use it from a component with `useQuery` or `useMutation` and a resource-named key, and invalidate that key from
     the mutations that change it.
- **A page:**
  1. Create `src/app/<route>/page.tsx`, a client component (`"use client"`), that composes components.
  2. Add its nav entry in `components/Shell` (`NAV_GROUPS`) and, if it has a badge, the count in `useCounts`.
  3. Keep shareable state in the URL.

## Checks

```bash
cd frontend
npm run lint          # eslint + tsc --noEmit
npx vitest run        # or `npm test` for coverage
npm run build         # the static export must build
```

From the repo root: `make frontend-lint`, `make frontend-test`, `make frontend-build` (the export, copied into the Python
package), or `make check` and `make build` for both sides.
