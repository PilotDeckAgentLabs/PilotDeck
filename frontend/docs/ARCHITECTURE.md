# PilotDeck Frontend Architecture

This document describes the frontend architecture for developers working on the Vue 3 UI.

> **For complete system architecture**, see [../../docs/ARCHITECTURE.md](../../docs/ARCHITECTURE.md)

---

## Technology Stack

- **Framework**: Vue 3 (Composition API)
- **State Management**: Pinia
- **Router**: Vue Router 5
- **Build Tool**: Vite 5
- **Language**: TypeScript
- **Styling**: CSS Variables (Design Tokens) with Dark/Light theme support

---

## Directory Structure

```text
src/
  features/tasks/       model, API, board, filters, forms, timeline and reports
  features/projects/    model, API, store, project views and timeline/
  api/                  shared HTTP, auth, operations, priority and response types
  components/           shared UI and operations
  composables/          theme and notifications
  pages/                login
  router/               lazy feature routes and session guards
  stores/               authentication
  styles/               global styles and tokens
```

## Routing and state

- `/` redirects to `/tasks`. `useTaskBoard` synchronizes the optional `project` and `task` query parameters with the selected scope and detail. Visible pages refresh the board every 20 seconds. Version checks avoid downloading unchanged evidence. `useTaskFilters` owns search, sorting and recommendation. Display sorting leaves recommendations in the priority and FIFO order returned by the server.
- `/projects` uses `features/projects/store.ts` for project data, filters and ordering. `features/projects/finances.ts` handles legacy order fields and computes the same totals for display and saving. The detail modal fetches its own timeline. `TimelineEntry.kind` distinguishes runs from events while preserving each event's original `type`.
- `/login` is public. `stores/auth.ts` stores the session user. Non-admin users land on `/projects` and have no task controls. Authentication requests live in `api/auth.ts`.

## Task components

`TasksPage` displays `TaskSummary` rows and opens `TaskDetail`. The detail includes a snapshot, ordered events and server-provided `availableActions`. `TaskActions` renders fields for those actions, `TaskTimeline` shows receipts and `TaskReport` renders report revisions and evidence.

## Component Architecture

### Timeline Component System

**Design Philosophy**: Modern, user-friendly Agent activity visualization

#### 1. AgentTimeline.vue (Container)
- Merges AgentRun and AgentEvent data
- Sorts chronologically (newest first)
- **Features**:
  - Real-time search (title/summary/agentId)
  - Type filter (All/Runs/Events)
  - Level filter (Info/Warn/Error)
  - Pagination (50 items per load)
  - Loading/Empty states

#### 2. TimelineItem.vue (Item Renderer)
- Unified component for both Run and Event types
- **Run Display**:
  - Status badge (running/completed/failed/cancelled)
  - Agent ID, duration, timestamps
  - Expandable metrics (DataViewer)
  - Links and tags
- **Event Display**:
  - Level indicator (debug/info/warn/error) with color coding
  - Type badge (note/action/result/error/milestone)
  - Expandable data (DataViewer)
- **Interactions**:
  - Click to expand/collapse details
  - Copy JSON button
  - Smooth animations (0.2-0.3s ease-in-out)

#### 3. DataViewer.vue (JSON Viewer)
- Recursive tree-view for any JSON data
- **Features**:
  - Syntax highlighting (strings, numbers, booleans, null)
  - Collapsible objects/arrays
  - Long string truncation with expand
  - Copy entire JSON or individual values
  - Recursion depth limit (max 3 levels)
  - Null/undefined/empty value handling

### Other Key Components

- **ProjectCard.vue**: Displays project summary with status, priority, progress, cost/revenue
- **ProjectDetailModal.vue**: Tabbed modal (Details + Agent Timeline)
- **ProjectFormModal.vue**: Form for creating/editing projects with validation
- **ProjectHeader.vue**: Project header with theme toggle, ops button, user menu
- **ProjectFiltersBar.vue**: Filter projects by status, priority, category, search query

**For detailed component documentation**, see [COMPONENTS.md](./COMPONENTS.md)

---

## Design System

### CSS Tokens (`styles/tokens.css`)

#### Light Theme
- Background: `#f6f7f9` (gradient overlay)
- Card: `#ffffff` with subtle shadow
- Primary: `#111827` (monochrome)
- Text: `#0f172a` (primary), `#334155` (secondary)

#### Dark Theme (`[data-theme='dark']`)
- Background: `#080b12` (deep space gradient)
- Card: `rgba(17, 24, 39, 0.92)` with backdrop blur
- Primary: `#e2e8f0`
- Text: `#f8fafc` (primary), `#cbd5e1` (secondary)

#### Semantic Colors
- **Status badges**: planning (blue), in-progress (orange), paused (gray), completed (green), cancelled (red)
- **Priority badges**: low (gray), medium (blue), high (orange), urgent (red)
- Both themes have corresponding color variants

#### Effects
- Border radius: `16px` (large), `8px` (small)
- Shadows: `--shadow-sm`, `--shadow-md`, `--shadow-lg`
- Backdrop blur: `blur(12px)`

---

## Build & Development

**Development**:
```bash
npm run dev  # Vite dev server at http://localhost:5173
```

**Build**:
```bash
npm run build  # TypeScript check + Vite build to dist/
```

**Preview**:
```bash
npm run preview  # Preview production build
```

Build output is served by Flask at `/` when `frontend/dist/` exists.

---

## API Integration

Feature clients use `src/api/http.ts`.
- Base URL: `/api`
- Session-based auth (cookies)
- Feature types in each `model.ts` and shared types in `src/api/types.ts`
- Error handling with toast notifications

**For complete API documentation**, see [../../server/docs/API_REFERENCE.md](../../server/docs/API_REFERENCE.md)

---

## Best Practices

### TypeScript Types
Always import types from `@/api/types.ts`:
```typescript
import type { Project, AgentRun, AgentEvent } from '@/api/types'
```

### Prop Validation
Use TypeScript interfaces for props:
```typescript
interface Props {
  required: string
  optional?: number
}

const props = withDefaults(defineProps<Props>(), {
  optional: 0
})
```

### CSS Variables
Use design tokens from `tokens.css`:
```css
.my-component {
  background: var(--card-bg);
  color: var(--text-primary);
  border-radius: var(--border-radius-sm);
  box-shadow: var(--shadow-md);
}
```

### Theme Support
Components automatically support dark/light themes via CSS variables. No JavaScript theme logic needed in components (handled by `[data-theme]` attribute on root).

---

**Last Updated**: 2026-02-11  
**Related Documentation**:
- [Component Reference](./COMPONENTS.md)
- [System Architecture](../../docs/ARCHITECTURE.md)
- [API Reference](../../server/docs/API_REFERENCE.md)
