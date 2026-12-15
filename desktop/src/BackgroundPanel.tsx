// Copyright (C) 2026 autentisitet
// SPDX-License-Identifier: GPL-3.0-or-later

import { useState } from 'react'
import { ArrowUpRight, BookOpenText, Search } from 'lucide-react'
import { text, type Language } from './i18n'
import type { BackgroundResult } from './types'

export default function BackgroundPanel({ language }: { language: Language }) {
  const [query, setQuery] = useState('')
  const [wikiLanguage, setWikiLanguage] = useState<Language>(language)
  const [result, setResult] = useState<BackgroundResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function lookup(event: React.FormEvent) {
    event.preventDefault()
    if (!query.trim() || busy || !window.paperrader) return
    setBusy(true); setError(''); setResult(null)
    try {
      setResult(await window.paperrader.background({ query: query.trim(), language: wikiLanguage }))
    } catch (caught) {
      const message = (caught as Error).message
      setError(message.includes('PAPERRADER_MAILTO') ? text(language, 'backgroundNeedsContact') : message)
    } finally {
      setBusy(false)
    }
  }

  return <div className="background-workspace">
    <p className="background-intro">{text(language, 'backgroundIntro')}</p>
    <form className="query-bar" onSubmit={lookup}>
      <label className="query-input"><Search size={18} /><input aria-label={text(language, 'backgroundQuery')} placeholder={text(language, 'backgroundQuery')} value={query} onChange={(event) => setQuery(event.target.value)} /></label>
      <label className="background-language"><span>{text(language, 'backgroundLanguage')}</span>
        <select value={wikiLanguage} onChange={(event) => setWikiLanguage(event.target.value as Language)}>
          <option value="en">English</option><option value="zh">中文</option>
        </select>
      </label>
      <button className="search-button" type="submit" disabled={!query.trim() || busy || !window.paperrader}><Search size={15} />{busy ? text(language, 'searchingSource') : text(language, 'backgroundSearch')}</button>
    </form>
    {!window.paperrader && <p role="alert" className="background-error">{text(language, 'browserOnly')}</p>}
    {error && <p role="alert" className="background-error">{error}</p>}
    <div className="result-heading"><div><h1>{text(language, 'backgroundResults')}</h1>
      <p>{result ? `${result.pages.length} ${text(language, 'backgroundCount')}` : ''}</p></div></div>
    {result && !result.pages.length && <p className="background-empty">{text(language, 'backgroundEmpty')}</p>}
    {result?.pages.map((page) => <article className="background-page" key={page.url}>
      <div><BookOpenText size={18} /><h2>{page.title}</h2></div>
      <p>{page.description || page.excerpt}</p>
      {page.description && page.excerpt && <p>{page.excerpt}</p>}
      <button type="button" onClick={() => window.paperrader?.openLink(page.url).catch((caught: Error) => setError(caught.message))}>
        {text(language, 'backgroundOpen')} <ArrowUpRight size={14} />
      </button>
    </article>)}
    <p className="verify-disclaimer">{text(language, 'backgroundDisclaimer')}</p>
  </div>
}
