const { app, BrowserWindow, ipcMain, shell } = require('electron');
const path = require('node:path');
const fs = require('node:fs');
const { randomBytes } = require('node:crypto');
const { spawn } = require('node:child_process');
let win, backend;
const apiToken = randomBytes(32).toString('hex');
const isDev = !app.isPackaged;
function createWindow() {
  win = new BrowserWindow({width:1440,height:920,minWidth:1120,minHeight:700,title:'DiskNova',backgroundColor:'#090c12',autoHideMenuBar:true,webPreferences:{preload:path.join(__dirname,'preload.cjs'),contextIsolation:true,nodeIntegration:false,sandbox:true}});
  if(isDev) win.loadURL('http://127.0.0.1:5173'); else win.loadFile(path.join(__dirname,'../dist-ui/index.html'));
  win.webContents.setWindowOpenHandler(({url})=>{if(url.startsWith('https:'))shell.openExternal(url);return{action:'deny'}});
}
function startBackend(){
  const exe=app.isPackaged?path.join(process.resourcesPath,'backend',process.platform==='win32'?'disknova-api.exe':'disknova-api'):null;
  if(exe) backend=spawn(exe,[],{env:{...process.env,DISKNOVA_API_TOKEN:apiToken},stdio:'ignore',windowsHide:true});
  else if (!isDev) { const py=process.platform==='win32'?'python':'python3'; backend=spawn(py,['-m','backend.main'],{cwd:path.join(__dirname,'..'),stdio:'ignore',windowsHide:true}); }
}
app.whenReady().then(()=>{startBackend();createWindow();app.on('activate',()=>{if(!BrowserWindow.getAllWindows().length)createWindow()})});
app.on('before-quit',()=>{if(backend&&!backend.killed)backend.kill()});
app.on('window-all-closed',()=>{if(process.platform!=='darwin')app.quit()});
ipcMain.handle('app:version',()=>app.getVersion());
ipcMain.handle('app:api-token',()=>apiToken);
ipcMain.handle('app:get-startup',()=>process.platform==='win32'&&app.isPackaged?app.getLoginItemSettings().openAtLogin:false);
ipcMain.handle('app:set-startup',(_event,enabled)=>{if(process.platform!=='win32'||!app.isPackaged)throw new Error('Le démarrage automatique est disponible dans l’application Windows installée.');if(typeof enabled!=='boolean')throw new Error('Invalid startup setting');app.setLoginItemSettings({openAtLogin:enabled});return app.getLoginItemSettings().openAtLogin});
ipcMain.handle('file:show-item',(_event,target)=>{if(typeof target!=='string'||target.length>4096)throw new Error('Invalid path');const resolved=path.resolve(target);if(!fs.existsSync(resolved))throw new Error('Path does not exist');shell.showItemInFolder(resolved);return true});
ipcMain.handle('file:open-path',async(_event,target)=>{if(typeof target!=='string'||target.length>4096)throw new Error('Invalid path');const resolved=path.resolve(target);if(!fs.existsSync(resolved))throw new Error('Path does not exist');const result=await shell.openPath(resolved);if(result)throw new Error(result);return true});
