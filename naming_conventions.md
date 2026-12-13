# Naming Conventions

Claude: Read this before generating UI components, API routes, or tests.

## UI Foundations

Accessibility: WCAG AA
Reference site: none specified
Component library: shadcn/ui + Tailwind
Color scheme: system (light/dark) with manual switch

## REQUIRED: Test IDs
```
data-testid="{area}-{element}[-{action}]"      trade-list-row, trade-detail-stop-save
data-testid="{area}-modal"                     stop-move-modal
data-testid="{area}-error" / "{area}-empty"
List rows: data-testid="trade-list-row" data-id={trade.id}
NOT: "saveBtn", "TradeList_row", ids containing ticker names
```

## REQUIRED: Modal Props
```ts
interface ModalProps {
  open: boolean;
  onClose: () => void;              // NOT onCancel, handleClose
  onSubmit: (values: T) => void;    // NOT onSave, onConfirm
}
```

## REQUIRED: Error State
```ts
const [error, setError] = useState<string | null>(null);      // NOT errorMsg, err
const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});  // NOT validationErrors
```

## Naming Patterns
| Thing | Pattern |
|-------|---------|
| Python modules, functions, variables | snake_case |
| Python classes, Pydantic models | PascalCase |
| Database tables / columns | snake_case, plural tables; every table has `owner_id` |
| API paths | `/api/kebab-case`, plural nouns |
| API JSON fields | camelCase (Pydantic alias), including in MCP tools |
| React components / files | PascalCase, `TradeList.tsx` |
| Hooks | `useTrades` |
| Calendar dates | `*_date` / `*Date` (US Eastern trade date) |
| Instants | `*_at` / `*At` (stored UTC) |
| Money and prices | NUMERIC in DB, Decimal in Python, string in JSON; NEVER float |
| Currency amounts | suffix currency when not USD: `value_eur` |
| Python tests | `test_*.py` |
| Frontend tests / e2e | `*.test.tsx` / `e2e/*.spec.ts` |
| Requirement traceability | requirement ID in test name or docstring, e.g. `TRD-P0-001` |

## Domain Words
Use: fill, trade, tranche, entry, add, stop, setup, plan, break (rule break), analysis.
NOT: position for a stored trade, order for a fill, violation for a break.

## Toolset-Enforced (No Action Needed)
| Tool | Enforces |
|------|----------|
| Ruff (lint and format) | Python style |
| TypeScript strict, ESLint, Prettier | Frontend style and types |
| Alembic | Migration file naming |
