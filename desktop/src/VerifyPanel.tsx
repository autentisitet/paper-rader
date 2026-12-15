// Copyright (C) 2026 autentisitet
// SPDX-License-Identifier: GPL-3.0-or-later

import { ArrowUpRight, CircleAlert, ScanSearch, Square } from 'lucide-react'
import { text, type Language } from './i18n'
import type { VerificationPaper, VerificationResult } from './types'

const labels = {
  matched: 'verifyMatched', conflict: 'verifyConflict',
  unconfirmed: 'verifyUnconfirmed', unavailable: 'verifyUnavailable',
} as const

export default function VerifyPanel({ language, input, onInput, onSubmit, result, busy, progress, onStop, openLink }: {
  language: Language
  input: string
  onInput: (value: string) => void
  onSubmit: (event: React.FormEvent) => void
  result: VerificationResult | null
  busy: boolean
  progress: number | null
  onStop: () => void
  openLink: (url: string) => void
}) {
  const count = input.split(/\r?\n/).filter((line) => line.trim()).length
  const renderPaper = (paper: VerificationPaper) => <div className="verify-paper" key={`${paper.title}-${paper.doi}`}>
    <strong>{paper.title}</strong>
    <span>{paper.authors.slice(0, 3).join(', ') || '—'} · {paper.year ?? '—'} · {paper.source}</span>
    {paper.doi && <span>DOI: {paper.doi}</span>}
    {paper.url_landing?.startsWith('https://') && <button type="button" onClick={() => openLink(paper.url_landing!)} title={text(language, 'openRecord')} aria-label={text(language, 'openRecord')}><ArrowUpRight size={16} /></button>}
  </div>

  return <div className="verify-workspace">
    <form onSubmit={onSubmit} className="verify-form">
      <label htmlFor="verify-lines">{text(language, 'verifyInput')}</label>
      <textarea id="verify-lines" rows={5} value={input} onChange={(event) => onInput(event.target.value)} placeholder={text(language, 'verifyPlaceholder')} />
      <div className="verify-actions"><span>{count} {text(language, 'verifyCount')} · {text(language, 'verifyHint')}</span>
        {busy ? <button type="button" className="stop-button" onClick={onStop}><Square size={15} />{text(language, 'stop')}</button> :
          <button type="submit" className="search-button" disabled={count < 1 || count > 5}><ScanSearch size={17} />{text(language, 'verify')}</button>}
      </div>
    </form>
    <div className="result-heading"><div><h1>{text(language, 'verifyResult')}</h1>
      <p>{busy && progress !== null ? `${text(language, 'verifyBusy')} ${progress} / ${count}` : result ? `${result.items.length} ${text(language, 'verifyCount')}` : ''}</p></div>
    </div>
    {result ? <div className="verify-list">
      {result.items.map((item, index) => <section className="verify-item" key={`${item.reference}-${index}`}>
        <div className="verify-item-head"><span className="reference-label">{index + 1}. {item.reference}</span><span className={`verify-status ${item.status}`}>{text(language, labels[item.status])}</span></div>
        {item.match && renderPaper(item.match)}
        {!item.match && item.candidates.length > 0 && <div className="verify-candidates"><strong>{text(language, 'verifyCandidate')}</strong>{item.candidates.map(renderPaper)}</div>}
        {!item.match && item.candidates.length === 0 && <p className="verify-muted">{text(language, 'verifyNoCandidate')}</p>}
        {Object.keys(item.errors).length > 0 && <div className="verify-errors"><CircleAlert size={14} /><span>{text(language, 'verifySourceErrors')}: {Object.keys(item.errors).join(', ')}</span></div>}
      </section>)}
    </div> : !busy && <div className="verify-empty"><ScanSearch size={31} /><strong>{text(language, 'verifyEmpty')}</strong></div>}
    <p className="verify-disclaimer">{text(language, 'verifyDisclaimer')}</p>
  </div>
}
