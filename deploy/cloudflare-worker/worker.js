// Puts catalogueai on your own domain through Cloudflare, in front of Cloud Run.
// Set ORIGIN in wrangler.toml to the Cloud Run URL (https://catalogueai-xxxx.a.run.app).
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const target = new URL(url.pathname + url.search, env.ORIGIN);
    const headers = new Headers(request.headers);
    headers.set("X-Forwarded-Host", url.host);
    const res = await fetch(target, {
      method: request.method,
      headers,
      body: ["GET", "HEAD"].includes(request.method) ? undefined : request.body,
      redirect: "manual",
    });
    return res;
  },
};
