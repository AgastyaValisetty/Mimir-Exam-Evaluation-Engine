# Mimir — UI Design System

> **Mimir** (Norse: *Mímir*), the god of wisdom and knowledge, guardian of the well of insight.  
> This system evaluates exams with the same omniscience.

---

## 1. Brand Overview

| Attribute | Value |
|-----------|-------|
| **Name** | Mimir |
| **Tagline** | *Wisdom in evaluation* |
| **Vibe** | Clean, monochrome, minimal — serious internal tool |
| **Inspiration** | Apple, Stripe, a monochrome-minimal GitHub |
| **Target users** | University faculty + admins; daily use, long sessions |

---

## 2. Tech Stack (MANDATORY)

- **Vite** (build tool) + **React** (UI library)
- **React Router** (routing)
- **Axios** (HTTP client)
- **Plain CSS** or **CSS Modules** (no Tailwind, no styled-components, no CSS-in-JS libraries)
- **NO** TanStack Query / React Query
- **NO** Redux, Zustand, Jotai, or any state management library
- **NO** UI component libraries (MUI, Chakra, Radix, etc.)
- **NO** Framer Motion or animation libraries — all animations via CSS transitions + keyframes

---

## 3. Layout

### 3.1 Sidebar (Fixed)

```
┌──────────┬──────────────────────────────────────────┐
│          │                                          │
│  SIDEBAR │            MAIN CONTENT                  │
│  240px   │                                          │
│          │                                          │
│  ◉ Logo  │                                          │
│          │                                          │
│  📤 Upload   (active: bg tint, left bar accent)    │
│  📋 Jobs                                            │
│  📊 Dashboard                                       │
│  🛡️ Admin   (only if is_admin)                     │
│  ────────                                           │
│  👤 Profile                                         │
│          │                                          │
│  🌙 Dark  │                                          │
│  toggle  │                                          │
│          │                                          │
└──────────┴──────────────────────────────────────────┘
```

- Sidebar: fixed, `240px` wide, full viewport height
- Logo/brand at top: **Mimir** in medium weight, small
- Nav items: icon + label, left-aligned
- Active nav: subtle background tint (`var(--accent)` at 10% opacity) + 3px left accent bar
- Bottom section: theme toggle, user avatar/name, sign out
- No collapsible — always visible (this is an internal tool, screen space isn't precious)

### 3.2 Content Area

- Left margin equals sidebar width (240px)
- Max content width: `960px`, centered within the remaining space
- Padding: `32px 40px`
- Background: `var(--bg)` fills the entire area

---

## 4. Color Palette

### 4.1 Light Theme

```css
--bg:             #f5f5f4       /* warm off-white background */
--surface:        #ffffff       /* cards, panels */
--sidebar:        #fafaf9       /* slightly warmer than bg */
--border:         #e5e5e4       /* subtle borders */
--border-hover:   #d4d4d4       /* border on hover */

--text-primary:   #0c0c0d       /* near-black */
--text-secondary: #737373       /* muted gray */
--text-tertiary:  #a3a3a3       /* placeholder, disabled */

--accent:         #000000       /* pure black accent */
--accent-hover:   #262626       /* hover state */

--blue:           #2563eb       /* links, active states */
--blue-hover:     #1d4ed8

--success:        #16a34a       /* job complete */
--warning:        #d97706       /* retry / partial */
--error:          #dc2626       /* failed */

--shadow-sm:      0 1px 2px rgba(0,0,0,0.04)
--shadow-md:      0 4px 12px rgba(0,0,0,0.06)
--shadow-lg:      0 8px 30px rgba(0,0,0,0.08)
```

### 4.2 Dark Theme

```css
--bg:             #0a0a0b       /* deep near-black */
--surface:        #18181b       /* cards, panels */
--sidebar:        #09090b       /* darker than bg */
--border:         #27272a       /* subtle borders */
--border-hover:   #3f3f46

--text-primary:   #fafafa       /* white */
--text-secondary: #a1a1aa       /* muted gray */
--text-tertiary:  #52525b       /* placeholder, disabled */

--accent:         #ffffff       /* pure white accent */
--accent-hover:   #e4e4e7

--blue:           #3b82f6       /* links, active states */
--blue-hover:     #60a5fa

--success:        #22c55e
--warning:        #f59e0b
--error:          #ef4444

--shadow-sm:      0 1px 2px rgba(0,0,0,0.3)
--shadow-md:      0 4px 12px rgba(0,0,0,0.4)
--shadow-lg:      0 8px 30px rgba(0,0,0,0.5)
```

### 4.3 Color Usage Rules

- Accent (white/black) is reserved for: primary buttons, active nav indicator, logo
- Blue is for: clickable links, tag/chip backgrounds, subtle active indicators
- Never use blue for background fills — only for text/links/borders
- Status colors (success/warning/error) are used ONLY for job status badges and progress
- Cards and surfaces use `--surface` with `--border` — no colored card headers, no gradients

---

## 5. Typography

### 5.1 Font Stack

```css
/* Headings + Body */
--font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;

/* Code / Logs */
--font-mono: 'JetBrains Mono', 'Fira Code', 'Consolas', monospace;
```

- **Inter** loaded from Google Fonts (400, 500, 600 weights only — no 300, no 700+)
- **JetBrains Mono** loaded from Google Fonts (400 weight only)
- System fonts as fallback — no FOUT on slow networks

### 5.2 Type Scale

```css
--text-xs:   0.75rem  (12px)  — labels, metadata
--text-sm:   0.875rem (14px)  — body, table cells
--text-base: 1rem     (16px)  — default
--text-lg:   1.125rem (18px)  — section titles
--text-xl:   1.25rem  (20px)  — page title
--text-2xl:  1.5rem   (24px)  — hero / welcome
```

### 5.3 Line Height

```css
--leading-tight:   1.25   /* headings */
--leading-normal:  1.5    /* body */
--leading-relaxed: 1.625  /* prose / descriptions */
```

---

## 6. Spacing

Based on a 4px grid. All spacing values are multiples of 4.

```css
--space-1:  4px
--space-2:  8px
--space-3:  12px
--space-4:  16px
--space-5:  20px
--space-6:  24px
--space-8:  32px
--space-10: 40px
--space-12: 48px
--space-16: 64px
```

---

## 7. Border Radius

Balanced between sharp and rounded — the "premium utility" feel:

```css
--radius-sm:  4px   /* badges, inputs */
--radius-md:  8px   /* cards, panels, buttons, modals */
--radius-lg:  12px  /* modals, large containers */
--radius-full: 9999px /* pills, avatars */
```

---

## 8. Shadows

Only on elevated surfaces (modals, dropdowns, hovered cards). Never on static elements.

Light theme uses warm-toned shadows (`rgba(0,0,0,0.04–0.08)`).  
Dark theme uses denser shadows (`rgba(0,0,0,0.3–0.5)`).

---

## 9. Components

### 9.1 Buttons

| Variant | Style | Usage |
|---------|-------|-------|
| **Primary** | `--accent` bg, `--bg` text, `--radius-md` | Main CTA (Upload, Save, Create) |
| **Secondary** | transparent, `--border`, `--text-primary` text | Cancel, Back |
| **Danger** | `--error` bg, white text | Delete, Retry? (destructive only) |
| **Ghost** | no border, `--text-secondary`, hover fills 10% | Icon buttons, sidebar items |
| **Link** | `--blue`, underlined on hover | Inline actions |

States: default → hover (brightness shift) → active (slight scale 0.98) → disabled (opacity 0.4, no cursor)

### 9.2 Cards

- Background: `--surface`
- Border: `1px solid --border`
- Radius: `--radius-md`
- Padding: `--space-6`
- Hover: subtle shadow lift `--shadow-md`, no scale transform
- No colored headers — just stacked content with `--text-secondary` labels

### 9.3 Tables

- Full width, `--text-sm`
- Header: `--text-tertiary`, uppercase, 10px letter-spacing, border-bottom `2px`
- Rows: border-bottom `1px solid --border`
- Hover row: `--bg` (not surface), subtle
- Alternating rows: optional, use `--bg` at 50% opacity
- Empty state: centered icon + message in `--text-tertiary`
- Loading state: 3-4 skeleton rows (pulse animation)

### 9.4 Forms

- Labels: `--text-sm`, `--text-secondary`, `--space-2` below
- Inputs: `--surface` bg, `1px solid --border`, `--radius-sm`, `--space-3` padding
- Focus: `--blue` ring (`box-shadow: 0 0 0 2px var(--blue)`), no outline
- Error: `--error` border + `--error` text message below
- Disabled: `opacity 0.5`, `cursor: not-allowed`

### 9.5 Progress Bar

- Height: `6px`
- Background: `--border`
- Fill: `--blue`
- Transition: `width 0.3s ease` (already in our current code — keep this)
- Indeterminate (processing): striped animation

### 9.6 Badges / Status Pills

- `--radius-full`, small padding `--space-1 --space-2`
- `--text-xs`, uppercase
- Colors map to status:
  - `pending` → `--text-tertiary` bg tint
  - `processing` → `--blue` bg at 15% + `--blue` text
  - `completed` → `--success` bg at 15% + `--success` text
  - `failed` → `--error` bg at 15% + `--error` text
  - `retrying` → `--warning` bg at 15% + `--warning` text

### 9.7 Modals / Dialogs

- Overlay: fixed fullscreen, `rgba(0,0,0,0.5)` (dark) / `rgba(0,0,0,0.3)` (light)
- Content: `--surface`, `--radius-lg`, `--shadow-lg`, centered
- Padding: `--space-8`
- Close button: ghost, top-right
- Animation: fade in (overlay) + scale + fade (content), 200ms

### 9.8 Empty States

Every list/table page must handle:
- **Loading** — 3-4 skeleton rows with `--surface` bg + pulse animation
- **Empty** — centered icon (56px, `--text-tertiary`) + message + optional CTA
- **Error** — centered error icon + message + "Retry" button

### 9.9 Sidebar Navigation

- Items: `--space-4` padding, `--radius-sm`
- Icon: 20px, `--text-secondary` (active: `--accent`)
- Label: `--text-sm`, `--text-secondary` (active: `--text-primary`, weight 500)
- Active indicator: `3px` left border, `--accent`
- Hover: `--surface` background
- Section labels (if needed): `--text-xs`, uppercase, `--text-tertiary`, `--space-6` top margin

---

## 10. Animations & Transitions

**No animation libraries.** All animations are CSS-only.

| Element | Animation | CSS |
|---------|-----------|-----|
| Page enter | Fade in + slide up 8px | `@keyframes fadeInUp` 250ms ease-out |
| Sidebar hover | Background tint | `background-color 150ms ease` |
| Button hover | Slight brightness | `filter: brightness(1.1)` / `opacity` |
| Button active | Micro scale | `transform: scale(0.98)` 100ms |
| Card hover | Shadow lift | `box-shadow 200ms ease` |
| Modal open | Overlay fade + content scale | `opacity 200ms`, `transform: scale(0.95)→1` 200ms |
| Progress bar | Width change | `width 300ms ease` |
| Skeleton loading | Pulse shimmer | `@keyframes pulse` (opacity 0.3→1→0.3, 1.5s infinite) |
| Theme toggle | Instant (no transition) | — |
| Table row hover | Background tint | `background-color 100ms ease` |
| Dropdown / popover | Fade + slight scale | `opacity 150ms`, `transform: scale(0.97)→1` 150ms |

All easings use `ease` or `ease-out` — never `linear` (feels robotic), never `cubic-bezier` extravagances (no need).

---

## 11. Page-by-Page Specification

### 11.1 Login Page

- Centered card (max 400px), no sidebar
- Mimir logo/wordmark at top
- Username + password inputs
- "Sign In" primary button, full width
- Error state: inline red message above button
- Loading: button shows "Signing in…" + spinner
- Dark/light toggle available (persistent even before login)

### 11.2 Password Reset Page

- Same layout as Login
- Heading: "Set your password"
- Subtext: "Admin-assigned password needs to be changed"
- New password + confirm inputs
- Validation: min 6 chars, must match
- "Reset Password" primary button
- Success: auto-redirects to main app

### 11.3 Dashboard Page

- Welcome message: "Good morning, {username}"
- Stats row (3-4 cards): Total jobs, Completed, Failed, In Progress
- Recent jobs table (last 5), truncated
- Quick upload button in header area
- Empty state (new users): "No jobs yet — upload your first exam"

### 11.4 Upload Page

- Page title: "Upload Exam"
- File input: styled drop zone (dashed border, drag-and-drop support)
- Exam ID: text input (user types it)
- Selected file preview: name + size + chunk count
- "Upload" primary button
- Progress bar during upload (chunk-level: "Chunk 3/12")
- Result card on success: green, shows exam_id + filename
- Error card on failure: red, shows message
- Cancel button during upload (optional, nice-to-have)

### 11.5 Jobs List Page

- Page title: "Jobs"
- Filter bar: status dropdown, exam ID search, date range
- Table columns: ID, Exam ID, Filename, Status (badge), Created, Actions
- Pagination at bottom (if > 20 items)
- Click row → navigates to job detail
- Empty state: "No jobs found"
- Filtered empty state: "No jobs match these filters"

### 11.6 Job Detail Page

- Page title: "Job #{id}"
- Status badge + timestamps (created, started, completed)
- Live progress bar (polling or WS)
- Log viewer: monospace font, dark background (`--surface`), auto-scroll
- Results section (when complete): "Download Results" button
- Retry button (if failed): secondary button, with confirmation
- Back link to jobs list

### 11.7 Admin Panel (Users)

- Only visible if `is_admin = true`
- Page title: "User Management"
- Create user section: collapsible card with username + password fields + "Create" button
- Users table: ID, Username, Admin (badge), Force Reset (badge), Created, Delete action
- Delete: confirmation modal with `--error` styling
- Cannot delete admin users (delete button disabled + tooltip)
- Success/error messages inline

### 11.8 Profile / User Details Page

- Page title: "Profile"
- Card with user info: Username, Role (Admin/Faculty), Member since
- No edit functionality (profile is read-only)
- Theme preference toggle
- Sign out button

---

## 12. Responsiveness

Primary target is **desktop** (1280px+). The app should be usable but not beautiful on:
- **Tablet** (768px+): sidebar collapses to icon-only (48px), content adjusts
- **Mobile (<768px)**: sidebar becomes a bottom nav or hamburger menu

> This is an internal faculty tool used on laptops/desktops. Mobile is a courtesy, not a priority.

---

## 13. Dark/Light Theme Implementation

- CSS custom properties on `:root` and `[data-theme="dark"]`
- Theme toggle in sidebar bottom
- Preference stored in `localStorage('theme')`
- On load: check `localStorage` → fallback to `prefers-color-scheme` → default light
- Transition: instant swap (no fade — dark mode transitions often look laggy)

```css
:root {
  /* light theme vars */
}

[data-theme="dark"] {
  /* dark theme vars */
}
```

---

## 14. Folder Structure (Frontend)

```
src/
├── App.jsx
├── main.jsx
├── styles/
│   ├── variables.css      /* CSS custom properties (light + dark) */
│   ├── reset.css           /* minimal reset */
│   ├── global.css          /* body, scrollbar, font imports */
│   └── animations.css      /* keyframes */
├── components/
│   ├── Sidebar.jsx
│   ├── Button.jsx
│   ├── Card.jsx
│   ├── Modal.jsx
│   ├── Table.jsx
│   ├── Badge.jsx
│   ├── ProgressBar.jsx
│   ├── EmptyState.jsx
│   └── ThemeToggle.jsx
├── pages/
│   ├── Login.jsx
│   ├── ResetPassword.jsx
│   ├── Dashboard.jsx
│   ├── Upload.jsx
│   ├── JobsList.jsx
│   ├── JobDetail.jsx
│   ├── AdminPanel.jsx
│   └── Profile.jsx
├── hooks/
│   └── useTheme.js
├── api/
│   └── client.js           /* axios instance with base URL + auth interceptor */
└── utils/
    └── format.js           /* date, file size, etc. */
```

---

## 15. API Endpoints (Reference for UI)

All endpoints prefixed with `/api/v1`. Auth token sent as `Authorization: Bearer <token>`.

| Method | Path | Page |
|--------|------|------|
| POST | `/auth/login` | Login |
| POST | `/auth/refresh` | Login (silent) |
| POST | `/auth/reset-password` | ResetPassword |
| GET | `/auth/me` | Profile, Sidebar |
| GET | `/admin/users` | AdminPanel |
| POST | `/admin/users` | AdminPanel |
| DELETE | `/admin/users/:username` | AdminPanel |
| POST | `/uploads/init` | Upload |
| POST | `/uploads/:id/chunk` | Upload |
| POST | `/uploads/:id/complete` | Upload |
| GET | `/jobs` | JobsList, Dashboard |
| GET | `/jobs/:id` | JobDetail |
| WS | `/ws/jobs/:id` | JobDetail (live) |
| GET | `/jobs/:id/results` | JobDetail |
| POST | `/jobs/:id/retry` | JobDetail |
| GET | `/exams` | Upload (validate exam_id) |

---

*This document serves as the single source of truth for Mimir's frontend design. Any deviation from these specifications should be reflected here first.*