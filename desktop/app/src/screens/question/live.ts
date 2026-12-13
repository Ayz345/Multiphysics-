/**
 * Answers sent while the person is still on the card (B3's line, B5's values):
 * the service checks each as it is typed, and its refusal is said under the
 * value at once. Debounced; the card stays put (flow.geometry
 * takes any call returning {flow}). Continue then sends the final answer the
 * usual way, which moves on.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { api, type AnswerResult, type Json, type Txt } from "../../api";
import { useFlow } from "../../app/flow";

export function useLiveAnswer(cardId: string, delay = 450) {
  const flow = useFlow();
  const [refusal, setRefusal] = useState<Txt | null>(null);
  const timer = useRef<number | null>(null);
  const seq = useRef(0);
  const geometry = useRef(flow.geometry);
  geometry.current = flow.geometry;

  const cancel = useCallback(() => {
    if (timer.current) window.clearTimeout(timer.current);
    timer.current = null;
    seq.current++;
  }, []);

  const send = useCallback(
    async (value: Json): Promise<AnswerResult | null> => {
      const n = ++seq.current;
      try {
        const r = await geometry.current(() => api.answer(cardId, value));
        if (n === seq.current) setRefusal(r.refused?.text ?? null);
        return r;
      } catch {
        return null;
      }
    },
    [cardId],
  );

  const push = useCallback(
    (value: Json) => {
      if (timer.current) window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => {
        timer.current = null;
        void send(value);
      }, delay);
    },
    [send, delay],
  );

  useEffect(() => () => cancel(), [cardId, cancel]);
  return { push, send, cancel, refusal, setRefusal };
}
