import type { NextRequest } from "next/server";

const backend = process.env.API_URL || "http://127.0.0.1:8000";
async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const pathname = `/${path.join("/")}`;
  if (!/^\/v1\/(runs(?:\/[\w-]+(?:\/retry-save)?)?|memories(?:\/[\w-]+)?|sources(?:\/[\w-]+)?|settings|briefings|scheduler(?:\/[\w-]+)?|auth\/(?:login|logout|me))$/.test(pathname)) {
    return Response.json({ message: "Unknown API path" }, { status: 404 });
  }
  const target = new URL(pathname + request.nextUrl.search, backend);
  try {
    const forwardHeaders: Record<string, string> = { "Content-Type": "application/json" };
    const cookie = request.headers.get("cookie");
    if (cookie) forwardHeaders["cookie"] = cookie;
    const auth = request.headers.get("authorization");
    if (auth) forwardHeaders["authorization"] = auth;
    const idempotency = request.headers.get("idempotency-key");
    if (idempotency) forwardHeaders["idempotency-key"] = idempotency;
    const demoUser = request.headers.get("x-demo-user") || process.env.DEMO_USER;
    if (demoUser) forwardHeaders["x-demo-user"] = demoUser;

    const response = await fetch(target, {
      method: request.method,
      headers: forwardHeaders,
      body: request.method === "GET" ? undefined : await request.text(),
      cache: "no-store",
    });

    const resHeaders = new Headers();
    const contentType = response.headers.get("content-type") || "application/json";
    resHeaders.set("Content-Type", contentType);
    const disposition = response.headers.get("content-disposition");
    if (disposition) resHeaders.set("Content-Disposition", disposition);
    const setCookie = response.headers.get("set-cookie");
    if (setCookie) resHeaders.set("set-cookie", setCookie);

    return new Response(await response.text(), { status: response.status, headers: resHeaders });
  } catch {
    return Response.json({ message: "API 서버에 연결할 수 없습니다." }, { status: 503 });
  }
}
export { proxy as GET, proxy as POST, proxy as PATCH, proxy as DELETE };
