/** 安全桥接：只暴露渲染进程需要的能力，不开放完整 Node API。 */
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('birdApi', {
  chooseImage: () => ipcRenderer.invoke('choose-image'),
});
