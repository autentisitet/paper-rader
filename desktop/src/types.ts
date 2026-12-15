// Copyright (C) 2026 autentisitet
// SPDX-License-Identifier: GPL-3.0-or-later

export interface Subject { id: string; parent: string; label: string }
export interface Catalog { subjects: Subject[]; sources: string[]; version: string }
export interface UpdateInfo {
  current: string
  latest: string
  tag: string
  update_available: boolean
  url: string
  name: string
  published_at: string | null
}
export interface Paper {
  key: string
  title: string
  authors: string[]
  abstract: string
  year: number | null
  venue: string
  source: string
  subjects: string[]
  score: number
  score_breakdown: Record<string, number>
  citation_count: number | null
  url_landing: string | null
  url_pdf: string | null
  work_type: string
}
export interface SearchResult { papers: Paper[]; errors: Record<string, string>; report_path: string }
export interface VerificationPaper {
  title: string; doi: string | null; year: number | null; authors: string[]
  source: string; url_landing: string | null
}
export interface VerificationItem {
  reference: string
  status: 'matched' | 'conflict' | 'unconfirmed' | 'unavailable'
  match: VerificationPaper | null
  candidates: VerificationPaper[]
  errors: Record<string, string>
}
export interface VerificationResult { items: VerificationItem[] }
export interface BackgroundPage { title: string; description: string; excerpt: string; url: string }
export interface BackgroundResult { pages: BackgroundPage[] }
export interface ComponentInfo {
  id: string
  title: string
  description: string
  installed: boolean
  version: string | null
  installable: boolean
}
export type TaskMessage =
  | { type: 'event'; request_id: string; event: 'source_started' | 'source_finished' | 'source_failed' | 'reference_started' | 'reference_finished'; source?: string; index?: number; count?: number; message?: string }
  | { type: 'response'; request_id: string; result: SearchResult | VerificationResult }
  | { type: 'error'; request_id: string; message: string }

declare global {
  interface Window {
    paperrader?: {
      catalog: () => Promise<Catalog>
      updates: { check: () => Promise<UpdateInfo> }
      search: (id: string, params: { query: string; sources: string[]; subjects: string[]; limit: number }) => Promise<void>
      verify: (id: string, params: { references: string[]; sources: string[] }) => Promise<void>
      background: (params: { query: string; language: 'en' | 'zh' }) => Promise<BackgroundResult>
      cancel: (taskId: string) => Promise<boolean>
      openLink: (url: string) => Promise<void>
      components: {
        status: () => Promise<ComponentInfo[]>
        install: (component: string) => Promise<ComponentInfo>
        uninstall: (component: string) => Promise<{ component: string; removed: boolean }>
      }
      onTaskEvent: (listener: (event: TaskMessage) => void) => () => void
    }
  }
}
