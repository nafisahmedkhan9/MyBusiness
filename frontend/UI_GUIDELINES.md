# UI guidelines

These rules apply every time UI is created or changed in this project. Act as a
senior SaaS product designer and senior frontend engineer: the result should look
like a professionally designed product, not a recoloured page.

## Direction

A premium, minimal SaaS look with its own identity. Learn from these, never copy them:

- Linear: minimal layout and navigation
- Stripe: dashboards, typography, visual hierarchy
- Vercel: simplicity, subtle borders
- Attio: tables, filters, data presentation

Typeface: Inter. Subtle borders and shadows. No unnecessary gradients or colours.

## Process

1. Read the affected pages and components, and understand what they do.
2. Note what is inconsistent with this guide.
3. Give a short plan before a redesign or a new page. Small fixes need no plan.
4. Build from the shared pieces below. Add a new one only if nothing fits, and put it
   in `src/ui.tsx` so others can use it.
5. Check it in a browser (see the checklist).

## Development rules

- Never remove or break an existing feature.
- Never change API calls, endpoints or backend logic as part of UI work.
- Reuse existing business logic. No new dependency without a clear need.
- Show real data only. Say so when a figure is partial. Never invent sample numbers.

## System

- **Tokens** are at the top of `src/styles.css`: colour, spacing (`--s1` to `--s7`),
  radius, shadow, motion. Use them instead of new values.
- **Colour:** neutral greys plus one green accent. Red is only for errors, failures and
  deleting. Never show a state by colour alone; add text or an icon.
- **Components** in `src/ui.tsx`: `Button`, `IconButton` (with tooltip), `PageHeader`,
  `EmptyState`, `ErrorNote`, `Skeleton`, `StatusBadge`, `Segmented`, `SearchField`,
  `Modal`, `Popover`, `toast()`, `Icon`. Cards use the `card` class.
- **Layout:** `src/Shell.tsx` has the collapsible sidebar (a drawer below 900px), top
  bar, notifications and profile menu. New pages go in its `PAGES` list.
- **Data:** `usePoll` loads and refreshes. Keep old data on screen during a refresh.
- **Charts:** one axis, thin bars, a legend for two or more series, a tooltip that also
  works from the keyboard, and a table view. The two series colours were checked for
  colour blindness; check any new ones.

## Every page needs

- Loading, empty and error states, with a way to retry or a next step
- One primary button at most, with a verb that says what happens
- A busy state on buttons that save, and a toast when it worked
- A confirmation before deleting

## Checklist before finishing

- [ ] 1440, 1024, 768 and 375 px wide, with no sideways scrolling
- [ ] Keyboard only: visible focus, Escape closes menus, dialogs and the drawer
- [ ] Text contrast at least 4.5:1, control edges at least 3:1
- [ ] Long names and messages, and an account with no data
- [ ] Reduced motion respected; animations under about 250 ms
- [ ] `npm run build` passes
