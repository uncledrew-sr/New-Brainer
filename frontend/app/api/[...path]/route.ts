import type { NextRequest } from "next/server";

const backend = process.env.API_URL || "http://127.0.0.1:8000";
async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params;
  const pathname = `/${path.join("/")}`;
  if (!/^\/v1\/(runs(?:\/[\w-]+(?:\/retry-save)?)?|memories(?:\/[\w-]+)?|sources(?:\/[\w-]+)?|settings|briefings)$/.test(pathname)) return Response.json({ message: "Unknown API path" }, { status: 404 });
  const target = new URL(pathname + request.nextUrl.search, backend);
  try {
    const response = await fetch(target, { method: request.method, headers: { "Content-Type": "application/json", "X-Demo-User": process.env.DEMO_USER || "demo-user", ...(request.headers.get("Idempotency-Key") ? { "Idempotency-Key": request.headers.get("Idempotency-Key")! } : {}) }, body: request.method === "GET" ? undefined : await request.text(), cache: "no-store" });
    return new Response(await response.text(), { status: response.status, headers: { "Content-Type": "application/json" } });
  } catch { return Response.json({ message: "API 서버에 연결할 수 없습니다." }, { status: 503 }); }
}
export { proxy as GET, proxy as POST, proxy as PATCH };
