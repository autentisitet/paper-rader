// Copyright (C) 2026 autentisitet
// SPDX-License-Identifier: GPL-3.0-or-later

import { useState } from 'react'
import { ArrowLeft, BookOpenText, Download, RefreshCw } from 'lucide-react'
import type { Language } from './i18n'
import { text } from './i18n'
import type { UpdateInfo } from './types'

const content = {
  en: [
    ['Search', 'Enter a research query, choose academic sources, and run Search. Each source is queried independently; results are deduplicated and ranked together. A source error does not discard results returned by other sources.'],
    ['Verify citations', 'Enter one complete paper title or DOI per line, up to five. Use Title | DOI to compare both. Exact metadata matches are evidence that a record exists, not proof that every citation detail is correct. Conflicts need manual review; unconfirmed does not mean fabricated.'],
    ['Academic sources', 'DBLP covers computer-science publication metadata. IEEE Xplore is available when an API key is configured. Google Scholar and ACM Digital Library buttons open external browser searches; their pages are not scraped or imported.'],
    ['Concept background', 'Use the separate Background workspace to search English or Chinese Wikipedia. Set PAPERRADER_MAILTO first so Wikimedia receives an identifiable client contact. Encyclopedia pages are not saved as papers or used to verify citations.'],
    ['Optional components', 'Open the package icon in the top bar to manage optional components. PDF full-text extraction is optional: install it to let the shared Python pipeline read beyond abstracts, or uninstall it to free disk space. Only components from the fixed registry can be installed.'],
    ['Subjects', 'Subjects are optional. Select one or more fields to influence ranking: matching subjects receive a bonus, while confidently mismatched fields are capped. Missing subject metadata is not treated as a mismatch. Subjects are not a strict search filter.'],
    ['Reading results', 'Select a paper to inspect its abstract, source labels, subjects, and score breakdown. Scores prioritize reading; they do not measure scientific quality. Open record and Open PDF launch HTTPS links in your system browser.'],
    ['Local data', 'Each desktop search saves a Markdown report and paper metadata in the Electron user-data library. No PDF is downloaded by this preview; the PDF button opens its source URL. The CLI may use a separate library directory.'],
    ['What is not here yet', 'Topic subscriptions, tracking, Obsidian/Zotero export, and PDF downloads are still available through the paperrader CLI, not this desktop preview. The desktop app can check GitHub Releases and open the download page, but it does not replace itself in place yet.'],
    ['VS Code Ports', 'Forward port 5173 from the VS Code Ports panel to preview the interface in a browser. Browser preview cannot connect to the Python service; run pnpm --dir desktop dev and use its Electron window for searches.'],
  ],
  zh: [
    ['检索', '输入研究主题、选择数据源后执行检索。各数据源分别查询，结果合并去重并排序。单个来源失败不会丢弃其他来源已返回的论文。'],
    ['核验引用', '每行输入完整论文标题或 DOI，最多五条。用“标题 | DOI”同时核对两者。精确匹配只表明检索到了对应元数据，不代表引用的所有细节正确；冲突需要人工复查，未能确认不等于文献不存在。'],
    ['学术来源', 'DBLP 提供计算机科学出版物元数据；配置 API key 后可检索 IEEE Xplore。Google Scholar 与 ACM Digital Library 的按钮只打开浏览器检索，不抓取页面也不自动入库。'],
    ['概念背景', '在独立的“背景知识”工作区查询英文或中文维基百科。先设置 PAPERRADER_MAILTO，供 Wikimedia 识别客户端联系方式。百科页面不会入论文库，也不参与引用核验。'],
    ['可选组件', '点击顶部栏的包图标管理可选组件。PDF 全文抽取为可选：安装后共享 Python 管线可读取摘要之外的全文；卸载则释放磁盘空间。只能安装注册表内的固定组件。'],
    ['学科', '学科是可选的排序条件，不是严格过滤器。匹配学科会加分，明确错域会降权；缺少学科元数据的论文不会因此受罚。可同时选择多个学科。'],
    ['阅读结果', '选择论文可查看摘要、来源、学科及评分明细。分数只表示阅读优先级，不代表论文的科学质量。“打开论文页面”和“打开 PDF”会用系统浏览器打开 HTTPS 链接。'],
    ['本地数据', '桌面端每次检索会将 Markdown 报告和论文元数据保存到 Electron 的用户数据目录。本预览版不会下载 PDF；PDF 按钮只打开来源链接。CLI 可能使用另一个文献库目录。'],
    ['尚未接入', '话题订阅、定时追踪、Obsidian/Zotero 导出及 PDF 下载目前仍需使用 paperrader CLI。桌面端可以检查 GitHub Releases 更新并打开下载页面，但暂时不会原地覆盖当前程序。'],
    ['VS Code 端口', '可在 VS Code 的 Ports 面板转发 5173 端口，浏览器仅能预览界面，无法连接 Python 服务。运行 pnpm --dir desktop dev 后，请在弹出的 Electron 窗口中检索。'],
  ],
} as const

export default function Help({ language, version, onBack }: {
  language: Language; version: string; onBack: () => void
}) {
  const [update, setUpdate] = useState<UpdateInfo | null>(null)
  const [checking, setChecking] = useState(false)
  const [error, setError] = useState('')
  const check = () => {
    if (!window.paperrader || checking) return
    setChecking(true)
    setError('')
    window.paperrader.updates.check()
      .then((info) => setUpdate(info))
      .catch((err: Error) => setError(err.message))
      .finally(() => setChecking(false))
  }

  return <main className="help-view">
    <button className="back-command" onClick={onBack}><ArrowLeft size={16} />{text(language, 'backToSearch')}</button>
    <div className="help-title"><BookOpenText size={24} /><h1>{text(language, 'help')}</h1></div>
    <div className="help-sections">
      <section className="update-section">
        <h2>{text(language, 'updates')}</h2>
        <p>{text(language, 'updateCurrent')}: <strong>{version ? `v${version}` : '—'}</strong></p>
        {update && <p>
          {text(language, 'updateLatest')}: <strong>{update.tag}</strong>{' · '}
          {update.update_available ? text(language, 'updateAvailable') : text(language, 'updateUpToDate')}
        </p>}
        {error && <p className="update-error" role="alert">{text(language, 'updateCheckFailed')}: {error}</p>}
        <div className="update-actions">
          <button type="button" onClick={check} disabled={checking || !window.paperrader}>
            <RefreshCw size={14} />{checking ? text(language, 'checkingUpdates') : text(language, 'checkUpdates')}
          </button>
          {update?.update_available && <button type="button" onClick={() => window.paperrader?.openLink(update.url)}>
            <Download size={14} />{text(language, 'openRelease')}
          </button>}
        </div>
      </section>
      {content[language].map(([title, description]) => <section key={title}>
        <h2>{title}</h2><p>{description}</p>
      </section>)}
    </div>
  </main>
}
