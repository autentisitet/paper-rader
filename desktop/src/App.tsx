// Copyright (C) 2026 autentisitet
// SPDX-License-Identifier: GPL-3.0-or-later

import { useEffect, useMemo, useRef, useState } from 'react'
import { ArrowUpRight, BookOpenText, Check, ChevronDown, ChevronRight, CircleAlert, Download, ExternalLink, FileText, HelpCircle, Package, ScanSearch, Search, SlidersHorizontal, Square, X } from 'lucide-react'
import BackgroundPanel from './BackgroundPanel'
import ComponentsPanel from './ComponentsPanel'
import Help from './Help'
import VerifyPanel from './VerifyPanel'
import { scoreLabel, subjectLabel, text, type Language } from './i18n'
import type { Catalog, Paper, SearchResult, Subject, TaskMessage, UpdateInfo, VerificationResult } from './types'

const sourceLabels: Record<string, string> = {
  arxiv: 'arXiv', openalex: 'OpenAlex', crossref: 'Crossref', semantic_scholar: 'Semantic Scholar',
  europepmc: 'Europe PMC', zenodo: 'Zenodo',
  dblp: 'DBLP', ieee: 'IEEE Xplore',
}

function SubjectPicker({ subjects, selected, onChange, language }: {
  subjects: Subject[]; selected: string[]; onChange: (value: string[]) => void; language: Language
}) {
  const [filter, setFilter] = useState('')
  const [expanded, setExpanded] = useState<string[]>([])
  const byParent = useMemo(() => {
    const groups: Record<string, Subject[]> = {}
    for (const subject of subjects) (groups[subject.parent] ||= []).push(subject)
    return groups
  }, [subjects])
  const toggle = (id: string) => onChange(selected.includes(id) ? selected.filter((s) => s !== id) : [...selected, id])
  const match = filter.trim().toLowerCase()
  const renderGroup = (parent: string, depth = 0): React.ReactNode => (byParent[parent] || [])
    .filter((subject) => !match || subject.id.includes(match) || subject.label.toLowerCase().includes(match) ||
      subjectLabel(subject.id, subject.label, language).toLowerCase().includes(match) ||
      (byParent[subject.id] || []).some((child) => child.id.includes(match) || child.label.toLowerCase().includes(match) ||
        subjectLabel(child.id, child.label, language).toLowerCase().includes(match)))
    .map((subject) => {
      const children = byParent[subject.id]?.length || 0
      const open = !!match || expanded.includes(subject.id)
      return <div key={subject.id}>
        <div className={`subject-row depth-${depth}`}>
          <button type="button" className="tree-toggle" aria-label={`${text(language, open ? 'collapse' : 'expand')} ${subjectLabel(subject.id, subject.label, language)}`}
            disabled={!children} onClick={() => setExpanded(open ? expanded.filter((id) => id !== subject.id) : [...expanded, subject.id])}>
            {children ? (open ? <ChevronDown size={14} /> : <ChevronRight size={14} />) : null}
          </button>
          <label className="subject-label" title={subject.id}>
            <input type="checkbox" checked={selected.includes(subject.id)} onChange={() => toggle(subject.id)} />
            <span>{subjectLabel(subject.id, subject.label, language)}</span>
          </label>
        </div>
        {open && children ? renderGroup(subject.id, depth + 1) : null}
      </div>
    })

  return <section className="filter-section">
    <div className="section-title"><span>{text(language, 'subjects')}</span><span className="count">{selected.length || text(language, 'any')}</span></div>
    <label className="search-field subject-search"><Search size={15} /><input aria-label={text(language, 'findSubject')} placeholder={text(language, 'findSubject')} value={filter} onChange={(e) => setFilter(e.target.value.toLowerCase())} /></label>
    <div className="subject-tree">{renderGroup('')}</div>
    {selected.length > 0 && <div className="selected-subjects">
      {selected.map((id) => <button className="subject-chip" key={id} onClick={() => toggle(id)} title={`${text(language, 'remove')} ${id}`}>
        {subjectLabel(id, subjects.find((s) => s.id === id)?.label || id, language)}<X size={12} />
      </button>)}
    </div>}
  </section>
}

function Details({ paper, openLink, language }: { paper: Paper; openLink: (url: string) => void; language: Language }) {
  return <aside className="details">
    <div className="details-heading"><span>{text(language, 'paperDetails')}</span><span className="score-large">{paper.score.toFixed(1)}</span></div>
    <h2>{paper.title}</h2>
    <p className="byline">{paper.authors.length ? paper.authors.slice(0, 5).join(', ') : text(language, 'authorsUnavailable')}</p>
    <div className="details-meta"><span>{paper.venue || text(language, 'venueUnknown')}</span><span>{paper.year ?? text(language, 'yearUnknown')}</span><span>{paper.citation_count ?? '—'} {text(language, 'citations')}</span></div>
    <div className="link-actions">
      {paper.url_landing && <button onClick={() => openLink(paper.url_landing!)}><ArrowUpRight size={15} /> {text(language, 'openRecord')}</button>}
      {paper.url_pdf && <button onClick={() => openLink(paper.url_pdf!)}><FileText size={15} /> {text(language, 'openPdf')}</button>}
    </div>
    <div className="detail-block"><h3>{text(language, 'abstract')}</h3><p>{paper.abstract || text(language, 'abstractUnavailable')}</p></div>
    <div className="detail-block"><h3>{text(language, 'subjects')}</h3><p>{paper.subjects.join(' · ') || text(language, 'notClassified')}</p></div>
    <div className="detail-block"><h3>{text(language, 'scoreBreakdown')}</h3>
      {Object.entries(paper.score_breakdown).map(([key, value]) => <div className="metric" key={key}><span>{scoreLabel(key, language)}</span><strong>{value.toFixed(1)}</strong></div>)}
    </div>
  </aside>
}

export default function App() {
  const [language, setLanguage] = useState<Language>(() => {
    const saved = localStorage.getItem('paperrader-language')
    if (saved === 'en' || saved === 'zh') return saved
    return navigator.language.toLowerCase().startsWith('zh') ? 'zh' : 'en'
  })
  const [view, setView] = useState<'search' | 'help' | 'components'>('search')
  const [mode, setMode] = useState<'search' | 'verify' | 'background'>('search')
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  const [catalogError, setCatalogError] = useState('')
  const [query, setQuery] = useState('')
  const [subjects, setSubjects] = useState<string[]>([])
  const [sources, setSources] = useState<string[]>([])
  const [limit, setLimit] = useState(10)
  const [taskId, setTaskId] = useState('')
  const taskRef = useRef('')
  const [progress, setProgress] = useState<Record<string, { event: string; count?: number }>>({})
  const [error, setError] = useState('')
  const [results, setResults] = useState<SearchResult | null>(null)
  const [activeKey, setActiveKey] = useState('')
  const [referenceText, setReferenceText] = useState('')
  const [verification, setVerification] = useState<VerificationResult | null>(null)
  const [verifyProgress, setVerifyProgress] = useState<number | null>(null)
  const [updateInfo, setUpdateInfo] = useState<UpdateInfo | null>(null)
  const [updateDismissed, setUpdateDismissed] = useState(false)

  useEffect(() => {
    if (!window.paperrader) return
    window.paperrader.catalog().then((data) => { setCatalog(data); setSources(data.sources) }).catch((err: Error) => setCatalogError(err.message))
    window.paperrader.updates.check().then(setUpdateInfo).catch(() => {})
    return window.paperrader.onTaskEvent((message: TaskMessage) => {
      if (message.request_id !== taskRef.current) return
      if (message.type === 'event') {
        if (message.event === 'reference_started') setVerifyProgress((message.index ?? 0) + 1)
        if (message.source) {
          setProgress((prev) => ({ ...prev, [message.source!]: { event: message.event, count: message.count } }))
        }
      } else {
        setTaskId(''); taskRef.current = ''
        if (message.type === 'error') setError(message.message)
        else if ('items' in message.result) setVerification(message.result)
        else { setResults(message.result); setActiveKey(message.result.papers[0]?.key || '') }
      }
    })
  }, [])

  useEffect(() => {
    document.documentElement.lang = language === 'zh' ? 'zh-CN' : 'en'
    document.title = language === 'zh' ? 'paperrader · 论文检索' : 'paperrader · Paper Search'
    localStorage.setItem('paperrader-language', language)
  }, [language])

  const activePaper = results?.papers.find((paper) => paper.key === activeKey)
  const search = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!query.trim() || !sources.length || taskId || !window.paperrader) return
    setError(''); setProgress({}); setResults(null); setActiveKey('')
    try {
      const id = crypto.randomUUID()
      taskRef.current = id
      setTaskId(id)
      await window.paperrader.search(id, { query: query.trim(), subjects, sources, limit })
    } catch (err) { taskRef.current = ''; setTaskId(''); setError((err as Error).message) }
  }
  const verify = async (event: React.FormEvent) => {
    event.preventDefault()
    const references = referenceText.split(/\r?\n/).map((line) => line.trim()).filter(Boolean)
    if (!references.length || references.length > 5 || !sources.length || taskId || !window.paperrader) {
      setError(text(language, 'verifyEntryError'))
      return
    }
    setError(''); setProgress({}); setVerification(null); setVerifyProgress(null)
    try {
      const id = crypto.randomUUID()
      taskRef.current = id
      setTaskId(id)
      await window.paperrader.verify(id, { references, sources })
    } catch (err) { taskRef.current = ''; setTaskId(''); setError((err as Error).message) }
  }
  const toggleSource = (source: string) => setSources((prev) => prev.includes(source) ? prev.filter((s) => s !== source) : [...prev, source])
  const openLink = (url: string) => window.paperrader?.openLink(url).catch((err: Error) => setError(err.message))

  return <div className="app-shell">
    <header className="topbar">
      <div className="brand"><span className="brand-icon"><BookOpenText size={19} /></span><strong>paperrader</strong><span className="brand-divider" /> <span className="workspace-name">{text(language, 'workspace')}</span></div>
      <div className="header-actions">
        <span className="version">{catalog ? `v${catalog.version}` : text(language, 'localDesktop')}</span>
        <div className="language-control" role="group" aria-label={text(language, 'selectLanguage')}>
          <button type="button" lang="zh-CN" aria-pressed={language === 'zh'} onClick={() => setLanguage('zh')}>中文</button>
          <button type="button" lang="en" aria-pressed={language === 'en'} onClick={() => setLanguage('en')}>EN</button>
        </div>
        <button type="button" className={`help-command ${view === 'components' ? 'active' : ''}`} title={text(language, 'components')} aria-label={text(language, 'components')} onClick={() => setView('components')}><Package size={19} /></button>
        <button type="button" className={`help-command ${view === 'help' ? 'active' : ''}`} title={text(language, 'help')} aria-label={text(language, 'help')} onClick={() => setView('help')}><HelpCircle size={19} /></button>
      </div>
    </header>
    {updateInfo?.update_available && !updateDismissed && <div className="update-banner" role="status">
      <Download size={15} />
      <span>{text(language, 'updateAvailable')} {updateInfo.current} → {updateInfo.latest}</span>
      <button type="button" onClick={() => openLink(updateInfo.url)}>{text(language, 'openRelease')}</button>
      <button type="button" className="update-dismiss" aria-label={text(language, 'updateDismiss')} onClick={() => setUpdateDismissed(true)}><X size={14} /></button>
    </div>}
    {view === 'help' ? <Help language={language} version={catalog?.version || ''} onBack={() => setView('search')} />
      : view === 'components' ? <ComponentsPanel language={language} onBack={() => setView('search')} />
      : <div className={`workspace ${mode === 'background' ? 'background-layout' : ''}`}>
      {mode !== 'background' && <aside className="filters">
        <div className="filters-heading"><SlidersHorizontal size={17} /><strong>{text(language, 'searchFilters')}</strong></div>
        {mode === 'search' && <SubjectPicker subjects={catalog?.subjects || []} selected={subjects} onChange={setSubjects} language={language} />}
        <section className="filter-section"><div className="section-title"><span>{text(language, 'sources')}</span><span className="count">{sources.length}</span></div>
          {catalog?.sources.map((source) => <label className="source-row" key={source}><input type="checkbox" checked={sources.includes(source)} onChange={() => toggleSource(source)} /><span>{sourceLabels[source] || source}</span></label>)}
        </section>
        {mode === 'search' && <section className="filter-section">
          <div className="section-title">{text(language, 'externalSearch')}</div>
          <div className="external-actions">
            <button type="button" disabled={!query.trim() || !window.paperrader} onClick={() => openLink(`https://scholar.google.com/scholar?q=${encodeURIComponent(query.trim())}`)}><ExternalLink size={14} />Google Scholar</button>
            <button type="button" disabled={!query.trim() || !window.paperrader} onClick={() => openLink(`https://dl.acm.org/action/doSearch?AllField=${encodeURIComponent(query.trim())}`)}><ExternalLink size={14} />ACM DL</button>
          </div>
          <p className="external-note">{text(language, 'externalNote')}</p>
        </section>}
        {mode === 'search' && <section className="filter-section"><div className="section-title">{text(language, 'resultsPerSource')}</div><select aria-label={text(language, 'resultsPerSource')} value={limit} onChange={(e) => setLimit(Number(e.target.value))}>{[5, 10, 20, 50].map((n) => <option key={n}>{n}</option>)}</select></section>}
      </aside>}
      <main className="main-area">
        <div className="mode-switch" role="group" aria-label={text(language, 'workspace')}>
          <button type="button" aria-pressed={mode === 'search'} disabled={!!taskId} onClick={() => { setError(''); setMode('search') }}><Search size={15} />{text(language, 'search')}</button>
          <button type="button" aria-pressed={mode === 'verify'} disabled={!!taskId} onClick={() => { setError(''); setMode('verify') }}><ScanSearch size={15} />{text(language, 'verify')}</button>
          <button type="button" aria-pressed={mode === 'background'} disabled={!!taskId} onClick={() => { setError(''); setMode('background') }}><BookOpenText size={15} />{text(language, 'background')}</button>
        </div>
        {mode === 'background' ? <BackgroundPanel language={language} /> : mode === 'search' ? <>
        <form className="query-bar" onSubmit={search}><label className="query-input"><Search size={20} /><input aria-label={text(language, 'searchPapers')} placeholder={text(language, 'searchPlaceholder')} value={query} onChange={(e) => setQuery(e.target.value)} /></label>
          {taskId ? <button type="button" className="stop-button" onClick={() => void window.paperrader?.cancel(taskId)}><Square size={15} /> {text(language, 'stop')}</button> : <button className="search-button" disabled={!catalog || !query.trim() || !sources.length}><Search size={16} /> {text(language, 'search')}</button>}
        </form>
        {(!window.paperrader || catalogError || error) && <div role="alert" className="error-banner"><CircleAlert size={17} /><span>{!window.paperrader ? text(language, 'browserOnly') : catalogError || error}</span></div>}
        {results && Object.keys(results.errors).length > 0 && <div className="source-errors" role="status">
          <CircleAlert size={16} />
          <div><strong>{text(language, 'sourceErrors')}</strong>
            {Object.entries(results.errors).map(([source, message]) => <p key={source}><b>{sourceLabels[source] || source}:</b> {message}</p>)}
          </div>
        </div>}
        {Object.keys(progress).length > 0 && <div className="progress-strip">{Object.entries(progress).map(([source, status]) => <span key={source} className="progress-item"><span className={status.event === 'source_started' ? 'pulse' : status.event === 'source_failed' ? 'error-dot' : 'done-dot'} />{sourceLabels[source] || source}: {status.event === 'source_started' ? text(language, 'searchingSource') : status.event === 'source_failed' ? text(language, 'unavailable') : `${status.count} ${text(language, 'found')}`}</span>)}</div>}
        <div className="result-heading"><div><h1>{text(language, 'searchResults')}</h1><p>{taskId ? text(language, 'searching') : results ? `${results.papers.length} ${text(language, 'papers')} · ${Object.keys(results.errors).length} ${text(language, 'unavailableSources')}` : ''}</p></div>{results && <span className="report-label" title={results.report_path}>{text(language, 'reportSaved')} <Check size={14} /></span>}</div>
        <div className="result-layout">
          <div className="result-list">
            {results?.papers.map((paper) => <button key={paper.key} className={`paper-row ${activeKey === paper.key ? 'active' : ''}`} onClick={() => setActiveKey(paper.key)}>
              <span className="paper-main"><strong>{paper.title}</strong><small>{paper.authors.slice(0, 2).join(', ') || text(language, 'authorUnknown')} · {paper.venue || paper.source}</small><span className="paper-tags">{paper.subjects.slice(0, 2).map((subject) => <span key={subject}>{subjectLabel(subject, subject.split('.').at(-1)?.replaceAll('-', ' ') || subject, language)}</span>)}</span></span>
              <span className="paper-end"><strong>{paper.score.toFixed(1)}</strong><small>{paper.year ?? '—'}</small></span>
            </button>)}
            {!results && !taskId && <div className="empty-state"><BookOpenText size={35} strokeWidth={1.4} /><strong>{text(language, 'noSearch')}</strong></div>}
            {results && !results.papers.length && <div className="empty-state"><Search size={34} strokeWidth={1.4} /><strong>{text(language, 'noPapers')}</strong><span>{text(language, 'noPapersHint')}</span></div>}
          </div>
          {activePaper && <Details paper={activePaper} openLink={openLink} language={language} />}
        </div>
        </> : <>
          {(!window.paperrader || catalogError || error) && <div role="alert" className="error-banner"><CircleAlert size={17} /><span>{!window.paperrader ? text(language, 'browserOnly') : catalogError || error}</span></div>}
          <VerifyPanel language={language} input={referenceText} onInput={setReferenceText} onSubmit={verify}
            result={verification} busy={!!taskId} progress={verifyProgress}
            onStop={() => void window.paperrader?.cancel(taskId)} openLink={openLink} />
        </>}
      </main>
    </div>}
  </div>
}
