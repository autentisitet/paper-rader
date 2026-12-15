// Copyright (C) 2026 autentisitet
// SPDX-License-Identifier: GPL-3.0-or-later

import { contextBridge, ipcRenderer } from 'electron'

contextBridge.exposeInMainWorld('paperrader', {
  catalog: () => ipcRenderer.invoke('catalog:list'),
  updates: { check: () => ipcRenderer.invoke('updates:check') },
  search: (id: string, params: unknown) => ipcRenderer.invoke('search:start', id, params),
  verify: (id: string, params: unknown) => ipcRenderer.invoke('citation:start', id, params),
  background: (params: unknown) => ipcRenderer.invoke('background:lookup', params),
  cancel: (taskId: string) => ipcRenderer.invoke('search:cancel', taskId),
  openLink: (url: string) => ipcRenderer.invoke('link:open', url),
  components: {
    status: () => ipcRenderer.invoke('components:status'),
    install: (component: string) => ipcRenderer.invoke('components:install', component),
    uninstall: (component: string) => ipcRenderer.invoke('components:uninstall', component),
  },
  onTaskEvent: (callback: (message: unknown) => void) => {
    const listener = (_event: Electron.IpcRendererEvent, message: unknown) => callback(message)
    ipcRenderer.on('task:event', listener)
    return () => ipcRenderer.removeListener('task:event', listener)
  },
})
