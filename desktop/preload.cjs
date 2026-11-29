const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('disknova', Object.freeze({
  version: () => ipcRenderer.invoke('app:version'),
  apiToken: () => ipcRenderer.invoke('app:api-token'),
  getStartup: () => ipcRenderer.invoke('app:get-startup'),
  setStartup: (enabled) => ipcRenderer.invoke('app:set-startup', enabled),
  showItemInFolder: (path) => ipcRenderer.invoke('file:show-item', path),
  openPath: (path) => ipcRenderer.invoke('file:open-path', path),
}));
