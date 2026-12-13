import type { components } from "../api/schema";

type User = components["schemas"]["User"];

/** An account that has signed in on this device, for one-tap "Continue as" next time. */
export interface KnownAccount {
  userId: string;
  name: string;
  email: string | null;
}

const KEY = "accord.accounts";
const MAX = 6;

export function knownAccounts(): KnownAccount[] {
  try {
    const raw = window.localStorage.getItem(KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (a): a is KnownAccount =>
        typeof a === "object" &&
        a !== null &&
        typeof (a as KnownAccount).userId === "string" &&
        typeof (a as KnownAccount).name === "string",
    );
  } catch {
    return [];
  }
}

function save(accounts: KnownAccount[]): void {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(accounts.slice(0, MAX)));
  } catch {
    // Storage off: the device just won't remember the account.
  }
}

/** Most recent first. */
export function rememberAccount(user: User): void {
  const entry: KnownAccount = {
    userId: user.user_id,
    name: user.display_name,
    email: user.email ?? null,
  };
  save([entry, ...knownAccounts().filter((a) => a.userId !== user.user_id)]);
}

export function forgetAccount(userId: string): void {
  save(knownAccounts().filter((a) => a.userId !== userId));
}
