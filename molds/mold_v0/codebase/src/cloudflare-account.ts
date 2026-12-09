import { getProvider } from "./keyvault.js";

/**
 * The Cloudflare account the Workers AI calls go to (mold_v0-355). Not a secret: it is part of every Workers AI address
 * (https://api.cloudflare.com/client/v4/accounts/<id>/ai). It is kept where the inference gateway already reads it,
 * the cloudflare provider's upstream_url, so the gateway (src/gateway.ts forwards to upstream_url) and the server's own
 * calls (src/ask-model.ts) read the same one. Staff set it on Admin › Key vault beside the Cloudflare key; the
 * deployment's CLOUDFLARE_ACCOUNT_ID (or CF_ACCOUNT_ID) is the fallback when the provider has none.
 */
export const CLOUDFLARE = "cloudflare";
/** Where to find it, as the console's hint says. */
export const ACCOUNT_ID_WHERE = "Cloudflare dashboard › Account home › Account ID";
/** What the error says when there is none, pointing at the field. */
export const NO_ACCOUNT_ID = "no Cloudflare account ID: add the Account ID next to the Cloudflare key in Admin › Key vault";

/** The account id in an upstream address (.../accounts/<id>/...), or null. */
export const accountInUrl = (u: string | null | undefined) => u?.match(/\/accounts\/([^/?#]+)/)?.[1] ?? null;

/** Workers AI's address for an account: the provider's upstream_url. */
export const cloudflareUpstream = (id: string) => `https://api.cloudflare.com/client/v4/accounts/${id}/ai`;

/** A pasted account id, checked: 32 hexadecimal characters (spaces around it dropped, capitals taken). Throws in words. */
export function checkAccountId(v: unknown): string {
  const id = typeof v === "string" ? v.trim().toLowerCase() : "";
  if (!id) throw new Error(`Account ID is required (${ACCOUNT_ID_WHERE})`);
  if (!/^[0-9a-f]{32}$/.test(id)) throw new Error(`Account ID: 32 letters and digits (0-9, a-f), as shown at ${ACCOUNT_ID_WHERE}`);
  return id;
}

/** The deployment's own setting, when one is set. */
export const accountFromEnv = () => (process.env.CLOUDFLARE_ACCOUNT_ID ?? process.env.CF_ACCOUNT_ID ?? "").trim() || null;

/** The account id every Cloudflare call uses: the provider's (Key vault), else the environment's; null when neither. */
export async function cloudflareAccountId(): Promise<string | null> {
  return accountInUrl((await getProvider(CLOUDFLARE))?.upstream_url) ?? accountFromEnv();
}

/**
 * The upstream_url that holds `id`: the stored address with its account swapped when it already names one (so a
 * different Cloudflare host someone set keeps its form), else Workers AI's own address.
 */
export function upstreamWithAccount(stored: string | null | undefined, id: string): string {
  return stored && accountInUrl(stored) ? stored.replace(/\/accounts\/[^/?#]+/, `/accounts/${id}`) : cloudflareUpstream(id);
}
