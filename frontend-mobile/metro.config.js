/**
 * Dev only. The phone already reaches Metro (:8081), so API calls to /api/* ride the same port and are
 * forwarded to the web dev server (:5199), which proxies each prefix to its backend service. This avoids
 * opening a second inbound port on the Mac. Not used by production builds.
 */
const { getDefaultConfig } = require("expo/metro-config");
const http = require("http");

const config = getDefaultConfig(__dirname);
const TARGET = { host: "127.0.0.1", port: 5199 };

config.server = {
  ...config.server,
  enhanceMiddleware: (middleware) => (req, res, next) => {
    // One line per request with the caller's address, so "can the phone reach the Mac?" is answerable from the log.
    console.log(`[dev-proxy] ${new Date().toISOString().slice(11, 19)} ${req.socket.remoteAddress} ${req.method} ${req.url.slice(0, 80)}`);
    if (!req.url.startsWith("/api/")) return middleware(req, res, next);
    const upstream = http.request(
      { ...TARGET, method: req.method, path: req.url, headers: { ...req.headers, host: `${TARGET.host}:${TARGET.port}` } },
      (up) => {
        res.writeHead(up.statusCode ?? 502, up.headers);
        up.pipe(res);
      },
    );
    upstream.on("error", () => {
      res.statusCode = 502;
      res.end("dev proxy: web dev server on :5199 is not reachable");
    });
    req.pipe(upstream);
  },
};

module.exports = config;
