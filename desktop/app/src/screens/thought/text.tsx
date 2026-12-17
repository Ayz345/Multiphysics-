/**
 * Saying a thought card's Text. Plain sentences go through the app's one keyed-text system
 * (`tx` from useSettings: "app" by key, args filled into the window language's template;
 * "core" and "study" verbatim). <Said> lays a keyed sentence out with its numbers in mono
 * (<Num>), as the cards show them: the args are filled into the same template, each numeric
 * value wrapped. Anything that cannot be laid out that way is said as `tx` says it.
 */
import { Fragment, type ReactNode } from "react";
import type { Txt } from "../../api/types";
import { useSettings } from "../../app/settings";
import { textTemplate, thoughtArg } from "../../i18n/text";
import { useQuantityName } from "../../i18n/quantities";
import { Num } from "../../ui/thought";

/**
 * A keyed thought sentence laid out from the window language's template, each arg said by the shared
 * rule (i18n/text.ts thoughtArg: raw numbers in the window's way, unit ids as signs or words, keyed
 * words translated); numbers in tabular figures (<Num>), the args named in `bold` white.
 */
export function Said({ t, bold, mono = true }: { t: Txt | null | undefined; /** args shown white (<b>), e.g. a material in a closed line */ bold?: string[]; /** numbers set apart (<Num>, tabular); a closed line keeps them plain */ mono?: boolean }) {
  const { tx, locale } = useSettings();
  const qn = useQuantityName();
  if (!t) return null;
  const tpl = t.source === "app" && t.key && t.args ? textTemplate(t.key, locale) : undefined;
  if (!tpl) return <>{tx(t)}</>;
  const parts = tpl.split(/\{(\w+)\}/g);
  const out: ReactNode[] = [];
  for (let i = 0; i < parts.length; i++) {
    if (i % 2 === 0) {
      if (parts[i]) out.push(<Fragment key={i}>{parts[i]}</Fragment>);
      continue;
    }
    const name = parts[i];
    const qid = name === "quantity" ? t.args?.quantity_id : null;
    const said = typeof qid === "string" && qid ? { text: qn(qid, i === 1 && !parts[0] ? "start" : "inside"), number: false } : thoughtArg(t, name, locale);
    if (!said) return <>{tx(t)}</>;
    if (bold?.includes(name)) out.push(<b key={i}>{said.text}</b>);
    else if (mono && said.number) out.push(<Num key={i}>{said.text}</Num>);
    else out.push(<Fragment key={i}>{said.text}</Fragment>);
  }
  return <>{out}</>;
}
