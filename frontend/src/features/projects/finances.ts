import type { OrderItem, Project } from './model'

// Older records stored expenses in cost, without an explicit kind.
type StoredOrder = Omit<Partial<OrderItem>, 'kind'> & { kind?: unknown; cost?: unknown }

function normalizeOrder(order: StoredOrder): OrderItem {
  const kind = String(order.kind || '')
  const amount = Number(order.amount || 0)
  const cost = Number(order.cost || 0)
  const hasKind = kind === 'income' || kind === 'expense'
  const legacyExpense = !hasKind && cost > 0 && amount === 0
  return {
    id: String(order.id),
    title: String(order.title || ''),
    kind: hasKind ? kind : legacyExpense ? 'expense' : 'income',
    amount: Math.max(0, (legacyExpense ? cost : amount) || 0),
    createdAt: String(order.createdAt || new Date().toISOString()),
    note: order.note ? String(order.note) : undefined,
  }
}

export function normalizeOrders(orders?: StoredOrder[]): OrderItem[] {
  if (!Array.isArray(orders)) return []
  return orders.map(normalizeOrder).sort((left, right) => right.createdAt.localeCompare(left.createdAt))
}

export function summarizeOrders(orders: readonly OrderItem[]) {
  let totalIncome = 0
  let totalExpense = 0
  for (const order of orders) {
    const amount = Number(order.amount || 0)
    if (order.kind === 'income') totalIncome += amount
    else totalExpense += amount
  }
  return { totalIncome, totalExpense, net: totalIncome - totalExpense }
}

function finiteAmount(value: unknown): number {
  const amount = Number(value)
  return Number.isFinite(amount) ? amount : 0
}

export function projectBudget(value: unknown): number {
  if (value && typeof value === 'object') {
    const budget = value as { planned?: unknown; total?: unknown; amount?: unknown }
    return finiteAmount(budget.planned ?? budget.total ?? budget.amount)
  }
  return finiteAmount(value)
}

function storedTotal(value: unknown): number {
  return value && typeof value === 'object' ? finiteAmount((value as { total?: unknown }).total) : 0
}

export function projectActualCost(project: Project & { actual_cost?: unknown }): number {
  const actual = project.actualCost ?? project.actual_cost
  return actual != null ? finiteAmount(actual) : storedTotal(project.cost)
}

export function projectRevenue(project: Project): number {
  return storedTotal(project.revenue)
}
