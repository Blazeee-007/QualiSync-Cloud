export type Session = {
  username: string;
  role: string;
  permissions: string[];
  access_token: string;
  refresh_token: string;
};

let session: Session | null = null;
let rotation: Promise<Session> | null = null;

export function setSession(next: Session | null) {
  session = next;
}

async function response(path: string, init: RequestInit, token?: string) {
  const headers = new Headers(init.headers);
  if (init.body) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", "Bearer " + token);
  try {
    return await fetch("/api/v1" + path, { ...init, headers });
  } catch (error) {
    if (error instanceof TypeError && !init.signal?.aborted) {
      throw new Error("Could not reach QualiSync. Check that the local stack is running and try again.");
    }
    throw error;
  }
}

async function checked(result: Response) {
  if (result.ok) return result;
  const body = await result.json().catch(() => null);
  if (!body && [502, 503, 504].includes(result.status)) {
    throw new Error("The console reached the gateway, but the API is unavailable (HTTP " + result.status + ").");
  }
  throw new Error(typeof body?.detail === "string" ? body.detail : "Request failed (" + result.status + ")");
}

async function refreshTokens(previous: Session) {
  const result = await checked(await response("/auth/refresh", {
    method: "POST", body: JSON.stringify({ refresh_token: previous.refresh_token }),
  }));
  const next: Session = await result.json();
  if (session?.refresh_token === previous.refresh_token) session = next;
  return next;
}

async function request(path: string, init: RequestInit) {
  const previous = session;
  let result = await response(path, init, previous?.access_token);
  if (result.status === 401 && previous && session && !path.startsWith("/auth/")) {
    try {
      if (session.access_token === previous.access_token) {
        rotation ??= refreshTokens(previous).finally(() => { rotation = null; });
        await rotation;
      }
      if (session?.username === previous.username) result = await response(path, init, session.access_token);
    } catch {
      if (session?.refresh_token === previous.refresh_token) {
        setSession(null);
        window.dispatchEvent(new Event("qualisync-session-expired"));
      }
    }
  }
  return checked(result);
}

export async function revokeSession() {
  const previous = session;
  setSession(null);
  if (!previous) return;
  const next = await rotation?.catch(() => undefined);
  const token = next?.username === previous.username ? next.refresh_token : previous.refresh_token;
  await response("/auth/logout", {
    method: "POST", body: JSON.stringify({ refresh_token: token }), signal: AbortSignal.timeout(5000),
  });
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  return (await request(path, init)).json();
}

export function write(path: string, method = "POST", payload?: object) {
  return api(path, { method, body: payload ? JSON.stringify(payload) : undefined });
}

export function liveEvents(signal: AbortSignal) {
  return request("/events", { signal });
}

export async function download(path: string, filename: string) {
  const result = await request(path, {});
  const url = URL.createObjectURL(await result.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
