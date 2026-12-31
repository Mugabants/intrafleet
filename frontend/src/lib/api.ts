// Empty = same origin: requests go to /api/v1 on this site and next.config.mjs proxies them to FastAPI.
// Set NEXT_PUBLIC_API_URL only if the browser must call the backend directly on another address.
export const API = process.env.NEXT_PUBLIC_API_URL ?? "";

export type VehicleStatus = "moving" | "idling" | "parked" | "offline" | "unknown" | "inactive";

export type EngineState = "on" | "cutting" | "cut" | "cut_unconfirmed" | "restoring" | "restore_queued" | "restore_unconfirmed";
/** by/at: the last command. problem: why the newest one was refused or dropped. trying: it's still being repeated. */
export type EngineInfo = { state: EngineState; by: string | null; at: string | null; problem: string | null; trying: boolean };

export type LiveVehicle = {
  vehicle_id: string;
  registration: string;
  name: string | null;
  status: VehicleStatus;
  connectivity: string;
  last_device_update: string | null;
  lat: number | null;
  lon: number | null;
  /** Road the vehicle is on, or while it stands still the last one it drove on. Null where the map has none. */
  road?: string | null;
  /** Town, or district and nearest town. Null outside Zimbabwe. */
  area?: string | null;
  /** Traccar reverse-geocoded address; only present when geocoding is enabled on the Traccar server. */
  address?: string | null;
  speed_kmh: number | null;
  course: number | null;
  ignition: boolean | null;
  battery_level: number | null;
  last_fix: string | null;
  /** Null where no engine cut-off relay is fitted. */
  engine?: EngineInfo | null;
  is_demo?: boolean;
};

export type FuelSummary = {
  source: "purchased";
  by_currency: { currency: string; litres: number; cost: number | null; refuels: number }[];
};

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

// The short-lived access token lives in memory only (not localStorage) to limit XSS exposure.
// The refresh token is an httpOnly cookie set by the backend, which JavaScript cannot read.
// After a reload, restoreSession() trades that cookie for a new access token, so users stay signed in.
let accessToken: string | null = null;
export const setToken = (t: string | null) => {
  accessToken = t;
};
export const hasToken = () => accessToken !== null;

// One refresh at a time: refresh tokens are single-use, so parallel refreshes would knock each other out.
let refreshing: Promise<boolean> | null = null;

// An Intrafleet admin viewing the app as a client: kept per browser tab, so a reload stays on that client.
const VIEWING_KEY = "viewing_client";
const viewedClient = () => (typeof window === "undefined" ? null : window.sessionStorage.getItem(VIEWING_KEY));

// Browser tabs share the refresh cookie, so they take turns too: two tabs refreshing together would sign one out.
const oneTabAtATime = async (fn: () => Promise<boolean>): Promise<boolean> =>
  typeof navigator !== "undefined" && navigator.locks ? await navigator.locks.request("intrafleet-refresh", fn) : fn();

export function restoreSession(): Promise<boolean> {
  refreshing ??= oneTabAtATime(async () => {
    try {
      const org = viewedClient();
      const res = await fetch(`${API}/api/v1/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(org ? { organization_id: org } : {}),
      });
      if (!res.ok) return false;
      const body = (await res.json()) as { access_token: string };
      setToken(body.access_token);
      return true;
    } catch {
      return false;
    }
  }).finally(() => {
    refreshing = null;
  });
  return refreshing;
}

async function send(path: string, init: RequestInit) {
  return fetch(`${API}/api/v1${path}`, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...init.headers,
    },
  });
}

export const PASSWORD_CHANGE_REQUIRED = "Password change required";
const TWO_STEP_REQUIRED = "Two-step set-up required";
/** Signing in: the password was right, and the code from the authenticator app comes next. */
export const CODE_REQUIRED = "Two-step code required";

/** The API's reason for refusing a request, as a sentence. Refused form values come as a list, one entry per field. */
function reason(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (!Array.isArray(detail)) return "";
  return (detail as { loc?: unknown[]; msg?: string }[])
    .map(({ loc, msg = "" }) => {
      if (msg.startsWith("Value error, ")) return msg.slice("Value error, ".length);
      const field = [...(loc ?? [])].reverse().find((x) => typeof x === "string" && x !== "body") as string | undefined;
      if (!field) return msg;
      const name = field.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
      return /^(String|Input) should /.test(msg) ? `${name} ${msg.replace(/^\w+ /, "")}` : `${name}: ${msg}`;
    })
    .filter(Boolean)
    .join(". ");
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res = await send(path, init);
  // Access tokens expire after a few minutes: renew from the cookie once and retry.
  if (res.status === 401 && !path.startsWith("/auth/") && (await restoreSession())) {
    res = await send(path, init);
  }
  if (!res.ok) {
    let detail = "";
    try {
      const body = (await res.json()) as { detail?: unknown };
      detail = reason(body.detail);
    } catch {
      /* no JSON body */
    }
    if (res.status === 401) throw new ApiError(detail || "Please sign in again", 401);
    // signed in with a temporary password: nothing works until they choose their own
    if (res.status === 403 && detail === PASSWORD_CHANGE_REQUIRED && typeof window !== "undefined"
        && window.location.pathname !== "/change-password") {
      window.location.assign("/change-password");
    }
    if (res.status === 403 && detail === TWO_STEP_REQUIRED && typeof window !== "undefined"
        && window.location.pathname !== "/two-step") {
      window.location.assign("/two-step");
    }
    throw new ApiError(detail || `Request failed (${res.status})`, res.status);
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

/** For an Intrafleet admin who can't open their authenticator app: a sign-in code by email. */
export const emailCode = (email: string, password: string) =>
  api<void>("/auth/login/email-code", { method: "POST", body: JSON.stringify({ email, password }) });

export async function login(email: string, password: string, code?: string) {
  const r = await api<{ access_token: string }>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password, code }),
  });
  window.sessionStorage.removeItem(VIEWING_KEY); // a fresh sign-in starts outside any client
  setToken(r.access_token);
}

/** Intrafleet admins: switch to a client's view (or back to the Admin area with null), then reload there. */
export async function viewAs(orgId: string | null) {
  const r = await api<{ access_token: string }>("/platform/view", {
    method: "POST",
    body: JSON.stringify({ organization_id: orgId }),
  });
  setToken(r.access_token);
  if (orgId) window.sessionStorage.setItem(VIEWING_KEY, orgId);
  else window.sessionStorage.removeItem(VIEWING_KEY);
  window.location.assign(orgId ? "/dashboard" : "/admin"); // a fresh page: no cached data from the other account
}

/** Where to go after signing in. */
export async function homePath(): Promise<string> {
  const me = await api<Me>("/auth/me");
  if (me.must_change_password) return "/change-password";
  if (me.two_step === "needed") return "/two-step";
  return me.is_platform_admin && !me.viewing_client ? "/admin" : "/dashboard";
}

export async function logout() {
  setToken(null);
  if (typeof window !== "undefined") window.sessionStorage.removeItem(VIEWING_KEY);
  try {
    await fetch(`${API}/api/v1/auth/logout`, { method: "POST", credentials: "include" });
  } catch {
    /* offline: the cookie still expires on its own */
  }
}

export type Me = {
  email: string | null;
  full_name: string | null;
  role: string | null;
  organization: string | null;
  currency: string | null;
  is_demo: boolean;
  is_platform_admin: boolean;
  viewing_client: { id: string; name: string } | null;
  must_change_password: boolean;
  /** Two-step sign-in. "needed": an Intrafleet admin who has to set it up first. "off": not used for this account. */
  two_step: "on" | "needed" | "off";
};

export async function changePassword(currentPassword: string, newPassword: string) {
  await api<void>("/auth/change-password", {
    method: "POST",
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  });
}
