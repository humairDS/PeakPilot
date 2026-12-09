// Installable-app (PWA) support: service worker registration and the
// "Install app" prompt. Imported once in main.jsx so the browser's install
// event is captured as early as possible.

let deferredPrompt = null;
const listeners = new Set();

const notify = () => listeners.forEach((listener) => listener());

if (typeof window !== "undefined") {
  // Chrome/Edge/Samsung Internet fire this when the app can be installed.
  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault(); // show our own button instead of the mini-bar
    deferredPrompt = event;
    notify();
  });

  window.addEventListener("appinstalled", () => {
    deferredPrompt = null;
    notify();
  });

  // Only in production: a caching service worker makes local development confusing.
  if ("serviceWorker" in navigator && import.meta.env.PROD) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js").catch((error) => {
        console.warn("Service worker registration failed:", error);
      });
    });
  }
}

export const isStandalone = () =>
  window.matchMedia?.("(display-mode: standalone)").matches || window.navigator.standalone === true;

export const isIOS = () => /iphone|ipad|ipod/i.test(window.navigator.userAgent);

export const canInstall = () => Boolean(deferredPrompt) && !isStandalone();

export const subscribeInstall = (listener) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export async function promptInstall() {
  if (!deferredPrompt) return false;
  deferredPrompt.prompt();
  const { outcome } = await deferredPrompt.userChoice;
  deferredPrompt = null;
  notify();
  return outcome === "accepted";
}
