export const priorityLabels = { urgent: '紧急', high: '高', medium: '中', low: '低' } as const
export type Priority = keyof typeof priorityLabels
export const priorityOrder = Object.keys(priorityLabels) as Priority[]
