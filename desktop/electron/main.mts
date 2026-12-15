// Copyright (C) 2026 autentisitet
// SPDX-License-Identifier: GPL-3.0-or-later

import { app, BrowserWindow, dialog, ipcMain, shell } from 'electron'
import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { existsSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { createInterface } from 'node:readline'

const desktopRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const projectRoot = resolve(desktopRoot, '..')
const tasks = new Map<string, ChildProcessWithoutNullStreams>()
const cancelled = new Set<string>()
let window: BrowserWindow | null = null
const devUrl = 'http://127.0.0.1:5173/'
const preview = process.argv.includes('--preview')
const COMPONENT_RE = /^[a-z][a-z0-9_-]{0,31}$/

function rendererUrl(): string {
  if (app.isPackaged || preview) return pathToFileURL(join(desktopRoot, 'dist', 'index.html')).href
  return devUrl
}

function assertTrustedSender(event: Electron.IpcMainInvokeEvent): void {
  if (!window || event.sender !== window.webContents ||
      event.senderFrame !== window.webContents.mainFrame || event.senderFrame.url !== rendererUrl()) {
    throw new Error('Untrusted renderer frame')
  }
}

function pythonCommand(): { executable: string; args: string[] } {
  if (app.isPackaged) {
    const pythonDir = join(process.resourcesPath, 'python', 'runtime')
    const executable = join(
      pythonDir,
      process.platform === 'win32' ? 'python.exe' : join('bin', 'python'),
    )
    return { executable, args: ['-m', 'paperrader.interface.bridge'] }
  }
  const executable = join(projectRoot, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
  if (!existsSync(executable)) throw new Error(`Python environment missing: ${executable}`)
  return { executable, args: ['-m', 'paperrader.interface.bridge'] }
}

function startBridge(
  method: string,
  params: object,
  taskId: string,
  send: (message: unknown) => void,
  timeoutMs = 180_000,
): void {
  const { executable, args } = pythonCommand()
  const libraryDir = app.isPackaged
    ? join(dirname(process.execPath), 'library')
    : join(app.getPath('userData'), 'library')
  const child = spawn(executable, args, {
    cwd: projectRoot,
    env: { ...process.env, PAPERRADER_LIBRARY: libraryDir, PYTHONUTF8: '1' },
    stdio: ['pipe', 'pipe', 'pipe'],
  })
  tasks.set(taskId, child)
  let settled = false
  let outputBytes = 0
  let stderr = ''
  const timeout = setTimeout(() => child.kill(), timeoutMs)
  child.stderr.on('data', (chunk: Buffer) => { stderr = (stderr + chunk.toString()).slice(-2000) })
  child.stdout.on('data', (chunk: Buffer) => {
    outputBytes += chunk.length
    if (outputBytes > 12 * 1024 * 1024 && !settled) {
      settled = true
      send({ type: 'error', request_id: taskId, message: 'Python response exceeded size limit' })
      child.kill()
    }
  })
  createInterface({ input: child.stdout }).on('line', (line) => {
    try {
      const message = JSON.parse(line) as Record<string, unknown>
      if (message.protocol !== 1 || message.request_id !== taskId) throw new Error('Invalid protocol response')
      if (message.type === 'response' || message.type === 'error') settled = true
      send(message)
    } catch {
      settled = true
      send({ type: 'error', request_id: taskId, message: 'Invalid response from Python service' })
      child.kill()
    }
  })
  child.on('error', (error) => {
    settled = true
    send({ type: 'error', request_id: taskId, message: error.message })
  })
  child.on('close', (code) => {
    clearTimeout(timeout)
    tasks.delete(taskId)
    if (!settled) send({ type: 'error', request_id: taskId, message: cancelled.has(taskId) ? 'Search cancelled' : stderr || `Task stopped (${code})` })
    cancelled.delete(taskId)
  })
  child.stdin.end(JSON.stringify({ protocol: 1, request_id: taskId, method, params }) + '\n')
}

app.whenReady().then(() => {
  if (app.isPackaged) {
    app.setPath('userData', join(dirname(process.execPath), 'userData'))
  }
  app.on('web-contents-created', (_event, contents) => {
    contents.on('will-attach-webview', (event) => event.preventDefault())
  })
  window = new BrowserWindow({
    width: 1360, height: 870, minWidth: 850, minHeight: 620,
    backgroundColor: '#f4f6f5',
    icon: app.isPackaged
      ? join(process.resourcesPath, 'icon.png')
      : join(desktopRoot, 'build', 'icon.png'),
    webPreferences: {
      preload: join(desktopRoot, 'dist-electron', 'preload.cjs'),
      contextIsolation: true, nodeIntegration: false, sandbox: true,
    },
  })
  window.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  window.webContents.on('will-navigate', (event) => event.preventDefault())
  window.webContents.session.setPermissionRequestHandler((_contents, _permission, callback) => callback(false))
  if (process.env.VITE_DEV_SERVER_URL) {
    if (process.env.VITE_DEV_SERVER_URL !== devUrl) throw new Error('Dev server must be local')
    void window.loadURL(devUrl)
  } else if (app.isPackaged || preview) {
    void window.loadFile(join(desktopRoot, 'dist', 'index.html'))
  } else {
    void window.loadURL(devUrl)
  }

  ipcMain.handle('catalog:list', async (event) => new Promise((resolveResult, reject) => {
    assertTrustedSender(event)
    const id = randomUUID()
    try {
      startBridge('catalog.list', {}, id, (raw) => {
        const message = raw as { type: string; result?: unknown; message?: string }
        if (message.type === 'response') resolveResult(message.result)
        if (message.type === 'error') reject(new Error(message.message))
      })
    } catch (error) { reject(error) }
  }))
  ipcMain.handle('updates:check', async (event) => new Promise((resolveResult, reject) => {
    assertTrustedSender(event)
    const id = randomUUID()
    try {
      startBridge('updates.check', {}, id, (raw) => {
        const message = raw as { type: string; result?: unknown; message?: string }
        if (message.type === 'response') resolveResult(message.result)
        if (message.type === 'error') reject(new Error(message.message))
      }, 30_000)
    } catch (error) { reject(error) }
  }))
  ipcMain.handle('components:status', async (event) => new Promise((resolveResult, reject) => {
    assertTrustedSender(event)
    const id = randomUUID()
    try {
      startBridge('components.status', {}, id, (raw) => {
        const message = raw as { type: string; result?: unknown; message?: string }
        if (message.type === 'response') resolveResult(message.result)
        if (message.type === 'error') reject(new Error(message.message))
      })
    } catch (error) { reject(error) }
  }))
  ipcMain.handle('components:install', async (event, component: unknown) => new Promise((resolveResult, reject) => {
    assertTrustedSender(event)
    if (typeof component !== 'string' || !COMPONENT_RE.test(component)) {
      reject(new Error('Invalid component name'))
      return
    }
    const id = randomUUID()
    try {
      startBridge('components.install', { component }, id, (raw) => {
        const message = raw as { type: string; result?: unknown; message?: string }
        if (message.type === 'response') resolveResult(message.result)
        if (message.type === 'error') reject(new Error(message.message))
      }, 300_000)
    } catch (error) { reject(error) }
  }))
  ipcMain.handle('components:uninstall', async (event, component: unknown) => new Promise((resolveResult, reject) => {
    assertTrustedSender(event)
    if (typeof component !== 'string' || !COMPONENT_RE.test(component)) {
      reject(new Error('Invalid component name'))
      return
    }
    const id = randomUUID()
    try {
      startBridge('components.uninstall', { component }, id, (raw) => {
        const message = raw as { type: string; result?: unknown; message?: string }
        if (message.type === 'response') resolveResult(message.result)
        if (message.type === 'error') reject(new Error(message.message))
      }, 300_000)
    } catch (error) { reject(error) }
  }))
  ipcMain.handle('search:start', (event, id: unknown, params: unknown) => {
    assertTrustedSender(event)
    if (typeof id !== 'string' || !/^[\w-]{8,64}$/.test(id) || tasks.has(id)) throw new Error('Invalid task ID')
    if (!params || typeof params !== 'object' || Array.isArray(params)) throw new Error('Invalid search request')
    startBridge('search.start', params, id, (message) => window?.webContents.send('task:event', message))
  })
  ipcMain.handle('citation:start', (event, id: unknown, params: unknown) => {
    assertTrustedSender(event)
    if (typeof id !== 'string' || !/^[\w-]{8,64}$/.test(id) || tasks.has(id)) throw new Error('Invalid task ID')
    if (!params || typeof params !== 'object' || Array.isArray(params)) throw new Error('Invalid citation request')
    startBridge('citation.verify', params, id, (message) => window?.webContents.send('task:event', message))
  })
  ipcMain.handle('background:lookup', (event, params: unknown) => new Promise((resolveResult, reject) => {
    assertTrustedSender(event)
    if (!params || typeof params !== 'object' || Array.isArray(params)) {
      reject(new Error('Invalid background lookup request'))
      return
    }
    const id = randomUUID()
    try {
      startBridge('background.lookup', params, id, (raw) => {
        const message = raw as { type: string; result?: unknown; message?: string }
        if (message.type === 'response') resolveResult(message.result)
        if (message.type === 'error') reject(new Error(message.message))
      })
    } catch (error) { reject(error) }
  }))
  ipcMain.handle('search:cancel', (event, taskId: unknown) => {
    assertTrustedSender(event)
    if (typeof taskId !== 'string') return false
    const child = tasks.get(taskId)
    if (!child) return false
    cancelled.add(taskId)
    child.kill()
    return true
  })
  ipcMain.handle('link:open', async (event, url: unknown) => {
    assertTrustedSender(event)
    if (typeof url !== 'string') return
    if (/[\x00-\x1f\x7f]/.test(url)) throw new Error('Invalid external URL')
    const parsed = new URL(url)
    if (parsed.protocol !== 'https:' || parsed.username || parsed.password) {
      throw new Error('Only HTTPS links without embedded credentials may be opened')
    }
    const trusted = new Set([
      'scholar.google.com', 'dl.acm.org', 'doi.org', 'arxiv.org', 'www.arxiv.org',
      'dblp.org', 'openalex.org', 'zenodo.org', 'www.ebi.ac.uk',
      'ieeexplore.ieee.org', 'www.semanticscholar.org',
      'en.wikipedia.org', 'zh.wikipedia.org',
    ])
    if (!trusted.has(parsed.hostname)) {
      const choice = await dialog.showMessageBox(window!, {
        type: 'question', buttons: ['Cancel', 'Open'], defaultId: 0, cancelId: 0,
        message: 'Open external website?', detail: parsed.toString(),
      })
      if (choice.response !== 1) return
    }
    await shell.openExternal(parsed.toString())
  })
})

app.on('before-quit', () => { for (const child of tasks.values()) child.kill() })
app.on('window-all-closed', () => app.quit())
