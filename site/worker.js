// Static host for LunarGround-Sim. The app is a single self-contained HTML file.
// "/" is served by assets as index.html; anything extensionless falls back to it.
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const res = await env.ASSETS.fetch(request);
    if (res.status === 404 && !url.pathname.includes(".")) {
      return env.ASSETS.fetch(new Request(new URL("/lunar_ground_sim.html", url), request));
    }
    return res;
  },
};
