/**
 * The one clock (MASAUSTU_RAPOR_v2 6.1): one time everything on the screen
 * follows. It ticks only while playing (5 steps a second, the stage in quiet
 * mode); otherwise it moves only when asked. No timer runs while idle.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { stage } from "../../stage/Stage";

export const PLAY_SECONDS = 20; // the whole run plays in about this long
export const PLAY_HZ = 5; // steps per second: the stage's quiet-mode cap
export const STEPS = 200; // an arrow key moves 1/STEPS of the run (Shift: 10x)

export interface Clock {
  t0: number;
  t1: number;
  t: number;
  playing: boolean;
  set(t: number): void;
  step(n: number): void;
  play(): void;
  pause(): void;
  toggle(): void;
}

export function useClock(t0: number, t1: number, start?: number): Clock {
  const [t, setT] = useState(start ?? t1);
  const [playing, setPlaying] = useState(false);
  const tRef = useRef(t);
  tRef.current = t;
  const clamp = useCallback((x: number) => Math.min(t1, Math.max(t0, x)), [t0, t1]);

  useEffect(() => {
    setT((p) => clamp(p));
  }, [clamp]);

  const set = useCallback((x: number) => setT(clamp(x)), [clamp]);
  const step = useCallback((n: number) => setT((p) => clamp(p + (n * (t1 - t0)) / STEPS)), [clamp, t0, t1]);
  const pause = useCallback(() => setPlaying(false), []);
  const play = useCallback(() => {
    if (tRef.current >= t1) setT(t0); // from the start when at the end
    setPlaying(true);
  }, [t0, t1]);
  const toggle = useCallback(() => (playing ? pause() : play()), [playing, play, pause]);

  // the only timer: while playing
  useEffect(() => {
    if (!playing) return;
    stage.setQuiet(true);
    const dt = (t1 - t0) / (PLAY_SECONDS * PLAY_HZ);
    const id = window.setInterval(() => {
      const next = Math.min(t1, tRef.current + dt);
      setT(next);
      if (next >= t1) setPlaying(false);
    }, 1000 / PLAY_HZ);
    return () => {
      window.clearInterval(id);
      stage.setQuiet(false);
    };
  }, [playing, t0, t1]);

  return { t0, t1, t, playing, set, step, play, pause, toggle };
}
