// The only thing you must edit: your deployed backend URL (no trailing slash).
export const BACKEND_URL = "https://voice-agent-production-2bfc1d95.up.railway.app";
export const WS_URL = BACKEND_URL.replace(/^http/, "ws") + "/ws";
