// The only thing you must edit: your deployed backend URL (no trailing slash).
// Local testing with Expo Go on the same Wi-Fi: "http://<your-laptop-ip>:8000" (voice will not work over plain http).
export const BACKEND_URL = "https://YOUR-APP-NAME.onrender.com";
export const WS_URL = BACKEND_URL.replace(/^http/, "ws") + "/ws";
