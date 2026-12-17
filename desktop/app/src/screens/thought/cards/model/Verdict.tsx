/**
 * The verdict line above the add line when the study cannot run here (model2.html ?zincir): an open
 * ring, the head in the bright tone ("It does not run on this machine as it is set up.", the service's
 * `verdict.text`), then the reasons in the dimmer tone (one per blocked solver in its row's words,
 * then the contract's, each said once) and, when the app's own safety setting is all that stops it,
 * the link that lifts it (the `switch` the service returned, in its own words). When the study can
 * run, the card draws no verdict: the Run button says it.
 */
import { useSettings } from "../../../../app/settings";
import { InfoLink } from "../../../../ui/thought";
import type { Switch, VerdictView } from "./types";
import "./model.css";

export function Verdict({ verdict, onSwitch, busy }: { verdict: VerdictView; onSwitch?(sw: Switch): void; busy?: boolean }) {
  const { t, tx } = useSettings();
  const sw = verdict.switch;
  const why = [...new Set(verdict.reasons.map((r) => tx(r)).filter(Boolean))].join(" ");
  return (
    <p className="tc-m-verdict" role="status" tabIndex={-1}>
      {verdict.text ? tx(verdict.text) : t("thought.model.verdict")}
      {why ? <span className="tc-m-verdict-why"> {why}</span> : null}
      {sw && onSwitch ? (
        <>
          {" "}
          <InfoLink onClick={busy ? undefined : () => onSwitch(sw)}>{sw.label ? tx(sw.label) : t("thought.model.verdict.switch")}</InfoLink>
        </>
      ) : null}
    </p>
  );
}
