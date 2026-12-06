/* Minimal service worker so the site can be installed on a phone's home screen. Always fetches fresh data. */
self.addEventListener('install', e => self.skipWaiting());
self.addEventListener('activate', e => self.clients.claim());
self.addEventListener('fetch', () => {});
