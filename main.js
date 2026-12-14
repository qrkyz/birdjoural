/**
 * Electron 主进程：
 * 1) 启动窗口加载 renderer/index.html
 * 2) 自动拉起 Python 后端（Flask），退出时一并关闭
 * 3) 提供「选择图片」对话框给渲染进程调用
 */
const { app, BrowserWindow, ipcMain, dialog } = require('electron');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');

let backendProcess = null;
let mainWindow = null;

function startBackend() {
  const isPackaged = app.isPackaged;
  const backendDir = path.join(__dirname, 'backend');
  const exeName = process.platform === 'win32' ? 'birdjournal-backend.exe' : 'birdjournal-backend';

  if (isPackaged) {
    // 安装包模式：优先用 PyInstaller 打好的后端可执行文件
    const exePath = path.join(process.resourcesPath, 'backend', exeName);
    if (fs.existsSync(exePath)) {
      backendProcess = spawn(exePath, [], { stdio: ['ignore', 'pipe', 'pipe'] });
    } else {
      // 打包里没带后端时，提示用户（不会静默失败）
      console.error('[backend] 未找到内置后端，请检查安装包完整性');
      return;
    }
  } else {
    // 开发模式：用本机 Python 直接跑源码
    const python = process.platform === 'win32' ? 'python' : 'python3';
    backendProcess = spawn(python, ['app.py'], {
      cwd: backendDir, stdio: ['ignore', 'pipe', 'pipe'],
    });
  }
  backendProcess.stdout.on('data', (d) => console.log('[backend]', d.toString().trim()));
  backendProcess.stderr.on('data', (d) => console.error('[backend]', d.toString().trim()));
  backendProcess.on('exit', (code) => console.log('[backend] 退出，code =', code));
}

ipcMain.handle('choose-image', async () => {
  const result = await dialog.showOpenDialog(mainWindow, {
    title: '选择一张鸟的照片',
    properties: ['openFile'],
    filters: [{ name: '图片', extensions: ['jpg', 'jpeg', 'png', 'webp'] }],
  });
  if (result.canceled || result.filePaths.length === 0) return null;
  return result.filePaths[0];
});

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1120,
    height: 760,
    minWidth: 900,
    minHeight: 600,
    title: '观鸟手账 BirdJournal',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  mainWindow.loadFile(path.join(__dirname, 'renderer', 'index.html'));
  // 开发时想看控制台可打开：mainWindow.webContents.openDevTools();
}

app.whenReady().then(() => {
  startBackend();
  createWindow();
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('before-quit', () => {
  if (backendProcess && !backendProcess.killed) {
    backendProcess.kill();
  }
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
