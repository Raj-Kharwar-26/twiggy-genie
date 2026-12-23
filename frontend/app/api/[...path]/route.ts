import { NextRequest, NextResponse } from "next/server";

async function forward(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const auth =
    pathname === "/api/auth/login" || pathname === "/api/auth/signup";
  const logout = pathname === "/api/auth/logout";
  const orderStream = request.method === "GET" && pathname.endsWith("/events");
  const origin = request.headers.get("origin");
  if (
    !/^\/api\/(chat|auth\/(login|logout|signup)|me(\/profile)?|restaurants(\/menus|\/R\d{3}\/menu)?|cart(\/items(\/D\d{4})?)?|orders(\/preview|\/[a-f0-9-]+(\/track|\/cancel|\/events)?)?|groups(\/[a-f0-9-]+(\/join|\/close|\/suggestions(\/[a-f0-9-]+\/accept)?)?)?)$/.test(
      pathname,
    )
  )
    return new NextResponse(null, { status: 404 });
  if (
    request.method !== "GET" &&
    (request.headers.get("x-twiggy") !== "web" ||
      (origin &&
        origin !==
          request.nextUrl.protocol + "//" + request.headers.get("host")))
  )
    return new NextResponse(null, { status: 403 });
  const token = request.cookies.get("twiggy_session")?.value;
  const headers = new Headers({ "Content-Type": "application/json" });
  const cursor = request.headers.get("last-event-id");
  const configuredApiUrl = process.env.TWIGGY_API_URL;
  const apiUrl = configuredApiUrl
    ? configuredApiUrl.includes("://")
      ? configuredApiUrl
      : `http://${configuredApiUrl}`
    : "http://127.0.0.1:8000";
  if (orderStream && cursor) headers.set("Last-Event-ID", cursor);
  if (token && !auth) headers.set("Authorization", "Bearer " + token);
  if (request.headers.get("X-Stage-Over-Budget") === "true")
    headers.set("X-Stage-Over-Budget", "true");
  try {
    const upstream = await fetch(
      apiUrl + pathname + search,
      {
        headers,
        method: request.method,
        cache: "no-store",
        redirect: "error",
        signal: orderStream ? request.signal : AbortSignal.timeout(pathname === "/api/chat" ? 45000 : 15000),
        body: request.method === "GET" ? undefined : await request.text(),
      },
    );
    if (orderStream && upstream.status === 204) return new NextResponse(null, {status:204});
    if ((pathname === "/api/chat" || orderStream) && upstream.ok)
      return new NextResponse(upstream.body, {
        headers: {
          "Content-Type": "text/event-stream",
          "Cache-Control": "no-store, no-transform",
          "X-Accel-Buffering": "no",
        },
      });
    const data = upstream.status === 204 ? null : await upstream.json();
    const response = new NextResponse(
      data === null
        ? null
        : JSON.stringify(auth && upstream.ok ? { authenticated: true } : data),
      {
        status: upstream.status,
        headers: {
          "Content-Type": "application/json",
          "Cache-Control": "private, no-store",
        },
      },
    );
    if (auth && upstream.ok)
      response.cookies.set("twiggy_session", data.token, {
        httpOnly: true,
        sameSite: "strict",
        secure: request.nextUrl.protocol === "https:",
        path: "/",
        expires: new Date(data.expires_at),
      });
    if (logout || (!auth && upstream.status === 401))
      response.cookies.delete("twiggy_session");
    return response;
  } catch {
    return NextResponse.json(
      { error: { message: "Cannot reach Twiggy. Please try again." } },
      { status: 503 },
    );
  }
}
export {
  forward as GET,
  forward as POST,
  forward as PATCH,
  forward as PUT,
  forward as DELETE,
};
