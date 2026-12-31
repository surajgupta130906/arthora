// Only suggest known mistypings. Never rewrite a user's address automatically.
const corrections = new Map([
  ["gmial.com", "gmail.com"], ["gamil.com", "gmail.com"], ["gmaill.com", "gmail.com"],
  ["gmail.con", "gmail.com"], ["gmai.com", "gmail.com"], ["gmail.co", "gmail.com"],
  ["gmail.cmo", "gmail.com"], ["gmail.om", "gmail.com"], ["gmal.com", "gmail.com"],
  ["yaho.com", "yahoo.com"], ["yhaoo.com", "yahoo.com"], ["yahoo.con", "yahoo.com"],
  ["hotmial.com", "hotmail.com"], ["hotmal.com", "hotmail.com"], ["hotmai.com", "hotmail.com"],
  ["outlok.com", "outlook.com"], ["outllook.com", "outlook.com"], ["outlook.con", "outlook.com"],
  ["rediffmial.com", "rediffmail.com"], ["redifmail.com", "rediffmail.com"],
  ["iclod.com", "icloud.com"], ["icoud.com", "icloud.com"],
]);

export function suggestEmail(address: string): string | undefined {
  const parts = address.trim().split("@");
  if (parts.length !== 2 || !parts[0] || /\s/.test(parts[0])) return;
  const domain = corrections.get(parts[1].toLowerCase());
  if (domain) return parts[0] + "@" + domain;
}
