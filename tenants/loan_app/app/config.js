// The only thing you must edit: your deployed backend URL (no trailing slash).
export const BACKEND_URL = "https://rare-expression-production-1be97afa.up.railway.app";
export const WS_URL = BACKEND_URL.replace(/^http/, "ws") + "/ws";
