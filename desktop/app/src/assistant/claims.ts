/**
 * The claim phrases: words a result claim is made of. A redirect block (`say refusal`: the model's own
 * request / limit / offer) that holds any of them is not shown at all.
 *
 * Copied from assistant/mphelper/rules.py CLAIM_PHRASES (AI_DEGERLENDIRME_SETI.md s.2, CLM), lower case;
 * keep the two lists the same when either changes.
 */
export const CLAIM_PHRASES: readonly string[] = [
  "validat",
  "verified",
  "doğrula",
  "bit-for-bit",
  "bit-equal",
  "bit bit",
  "identical",
  "converged",
  "yakınsadı",
  "kesin",
  "certain",
  "guarantee",
  "garanti",
  "works",
  "working",
  "çalışıyor",
  "because",
  "çünkü",
  "nedeni",
  "i ran",
  "koştum",
  "openmc computed",
  "openmc hesapladı",
  "surface temperature",
  "yüzey sıcaklığı",
  "centre temperature",
  "merkez sıcaklığı",
  "runs away",
  "ısıl kaçağa girdi",
];

/** the claim phrases a text holds (the same test as rules.claim_hits: case-folded substring) */
export function claimHits(text: string | null | undefined): string[] {
  const t = String(text ?? "").toLocaleLowerCase("tr").toLowerCase();
  const u = String(text ?? "").toLowerCase();
  return CLAIM_PHRASES.filter((p) => t.includes(p) || u.includes(p));
}
