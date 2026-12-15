// Copyright (C) 2026 autentisitet
// SPDX-License-Identifier: GPL-3.0-or-later

import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, Check, CircleAlert, Download, Package, RefreshCw, Trash2 } from 'lucide-react'
import type { Language } from './i18n'
import { text } from './i18n'
import type { ComponentInfo } from './types'

export default function ComponentsPanel({ language, onBack }: { language: Language; onBack: () => void }) {
  const [items, setItems] = useState<ComponentInfo[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState<string | null>(null)

  const load = useCallback(() => {
    if (!window.paperrader) return
    setError('')
    window.paperrader.components.status()
      .then((data) => setItems(data))
      .catch((err: Error) => setError(err.message))
  }, [])

  useEffect(() => {
    if (!window.paperrader) return
    load()
  }, [load])

  const run = (component: string, action: 'install' | 'uninstall') => {
    if (!window.paperrader || busy) return
    setError('')
    setBusy(component)
    const operation = action === 'install'
      ? window.paperrader.components.install(component)
      : window.paperrader.components.uninstall(component)
    operation
      .then(() => load())
      .catch((err: Error) => setError(err.message))
      .finally(() => setBusy(null))
  }

  return <main className="components-view">
    <button className="back-command" onClick={onBack}><ArrowLeft size={16} />{text(language, 'backToSearch')}</button>
    <div className="help-title"><Package size={24} /><h1>{text(language, 'components')}</h1></div>
    <p className="components-intro">{text(language, 'componentsIntro')}</p>
    <div className="components-actions">
      <button type="button" className="components-refresh" onClick={load} disabled={!window.paperrader}>
        <RefreshCw size={14} />{text(language, 'componentsRefresh')}
      </button>
    </div>
    {!window.paperrader && <div role="alert" className="error-banner"><CircleAlert size={17} /><span>{text(language, 'browserOnly')}</span></div>}
    {error && <div role="alert" className="error-banner"><CircleAlert size={17} /><span>{error}</span></div>}
    <div className="component-list">
      {items.map((item) => <section className="component-card" key={item.id}>
        <div className="component-card-heading">
          <strong>{item.title}</strong>
          {item.installed
            ? <span className="component-badge installed"><Check size={12} />{text(language, 'componentsInstalled')}{item.version ? ` v${item.version}` : ''}</span>
            : <span className="component-badge">{text(language, 'componentsNotInstalled')}</span>}
        </div>
        <p>{item.description}</p>
        <div className="component-actions-row">
          {item.installed
            ? <button type="button" className="component-uninstall" disabled={busy !== null} onClick={() => run(item.id, 'uninstall')}>
                <Trash2 size={14} />{busy === item.id ? text(language, 'componentsBusy') : text(language, 'componentsUninstall')}
              </button>
            : <button type="button" className="component-install" disabled={busy !== null || !item.installable} onClick={() => run(item.id, 'install')}>
                <Download size={14} />{busy === item.id ? text(language, 'componentsBusy') : text(language, 'componentsInstall')}
              </button>}
          {!item.installed && !item.installable && <span className="component-note">{text(language, 'componentsNotInstallable')}</span>}
        </div>
      </section>)}
    </div>
  </main>
}
