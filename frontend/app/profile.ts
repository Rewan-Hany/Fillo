export type Values = Record<string, string>;
export type Source = {
  file?: File; hash?: string; text?: string; cv?: boolean; certificate?: boolean;
  name: string; fields: Values; conflicts?: Record<string, string[]>;
  confidence?: Record<string, number>; sources?: Values;
};
export type Option = {value: string; origins: string[]; confidence?: number};
export const core = ["full_name","email","phone","address","city","country","date_of_birth"];
export const keys = [...core,"first_name","last_name","gender","education","experience","skills","summary","linkedin"];

export function issue(key: string, value: string) {
  if (!value.trim()) return "";
  if (key === "email" && !/^[^@\s]+@[^@\s]+\.\w+$/.test(value.trim())) return "Check email format";
  if (key === "phone" && !/^\+?\d{8,15}$/.test(value.replace(/[\s().-]/g,""))) return "Check phone format";
  if (key === "full_name" && value.trim().split(/\s+/).length < 2) return "Check full name";
  return "";
}

function canonical(key: string, text: string) {
  const value = text.normalize("NFC").trim().replace(/\s+/g," ");
  if (key === "phone") return value.replace(/[\s().-]/g,"");
  return key === "linkedin" ? value : value.toLowerCase();
}

export function merge(docs: Source[]) {
  const choices: Record<string, Option[]> = {};
  for (const key of keys) {
    const options = new Map<string, Option>();
    for (const doc of docs) {
      const primary = doc.fields[key];
      for (const raw of [primary, ...(doc.conflicts?.[key] || [])]) {
        if (!raw?.trim()) continue;
        const id = canonical(key, raw);
        const option: Option = options.get(id) || {value: raw.trim(), origins: []};
        const origin = doc.name + (doc.sources?.[key] === "ai" ? " · AI" : "");
        if (!option.origins.includes(origin)) option.origins.push(origin);
        const confidence = raw === primary ? doc.confidence?.[key] : undefined;
        if (confidence != null && (option.confidence == null || confidence > option.confidence))
          option.confidence = confidence;
        options.set(id, option);
      }
    }
    choices[key] = Array.from(options.values()).sort((a,b) =>
      Number(!!issue(key,a.value)) - Number(!!issue(key,b.value)) ||
      b.origins.length - a.origins.length || (b.confidence ?? 0) - (a.confidence ?? 0));
  }
  return choices;
}

export const vaultKey = "fillo.profile.v1";
const enc = new TextEncoder();
export async function derive(password: string, salt: Uint8Array) {
  const material = await crypto.subtle.importKey("raw", enc.encode(password), "PBKDF2", false, ["deriveKey"]);
  return crypto.subtle.deriveKey({name:"PBKDF2", salt, iterations:600000, hash:"SHA-256"},
    material, {name:"AES-GCM",length:256}, false, ["encrypt","decrypt"]);
}
export async function seal(values: Values, password: string) {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ciphertext = await crypto.subtle.encrypt({name:"AES-GCM",iv}, await derive(password,salt),
    enc.encode(JSON.stringify(values)));
  return JSON.stringify({salt:[...salt],iv:[...iv],data:[...new Uint8Array(ciphertext)]});
}
export async function openVault(payload: string, password: string): Promise<Values> {
  const {salt,iv,data} = JSON.parse(payload);
  const decrypted = await crypto.subtle.decrypt({name:"AES-GCM",iv:new Uint8Array(iv)},
    await derive(password,new Uint8Array(salt)),new Uint8Array(data));
  return JSON.parse(new TextDecoder().decode(decrypted));
}
