// Free mail services: a colleague's address there can't be guessed from the admin's.
const PUBLIC_MAIL = new Set([
  "gmail.com",
  "googlemail.com",
  "yahoo.com",
  "yahoo.co.in",
  "outlook.com",
  "hotmail.com",
  "live.com",
  "icloud.com",
  "proton.me",
  "protonmail.com",
  "rediffmail.com",
]);

/**
 * A likely work email for a new colleague: their first name at the admin's own company
 * domain ("Vikram Shah" + asha@coolair.in → vikram@coolair.in). Null when there is
 * nothing sensible to suggest, such as an admin on a free mail service.
 */
export function suggestEmail(
  name: string,
  adminEmail: string | null | undefined,
): string | null {
  const domain = adminEmail?.split("@")[1]?.trim().toLowerCase();
  if (!domain || PUBLIC_MAIL.has(domain)) return null;
  const first = name
    .trim()
    .split(/\s+/u)[0]
    ?.normalize("NFKD")
    .toLowerCase()
    .replace(/[^a-z0-9]/gu, "");
  return first ? `${first}@${domain}` : null;
}
