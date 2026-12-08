/// <reference types="vite/client" />

declare module "*.jpg" {
  const src: string;
  export default src;
}

declare module "*.png" {
  const src: string;
  export default src;
}

interface CyberSleuthBridge {
  getRuntimeInfo: () => Promise<{
    appVersion: string;
    platform: string;
    electronVersion: string;
    offlineOnly: boolean;
  }>;
  selectEvidenceFolder: () => Promise<{
    canceled: boolean;
    folderPath: string | null;
  }>;
}

interface Window {
  cybersleuth?: CyberSleuthBridge;
}
