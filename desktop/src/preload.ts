import { contextBridge, ipcRenderer } from "electron";

export interface RuntimeInfo {
  appVersion: string;
  platform: string;
  electronVersion: string;
  offlineOnly: boolean;
}

export interface FolderSelectionResult {
  canceled: boolean;
  folderPath: string | null;
}

contextBridge.exposeInMainWorld("cybersleuth", {
  getRuntimeInfo: (): Promise<RuntimeInfo> =>
    ipcRenderer.invoke("cybersleuth:runtime-info"),
  selectEvidenceFolder: (): Promise<FolderSelectionResult> =>
    ipcRenderer.invoke("cybersleuth:select-evidence-folder"),
});
