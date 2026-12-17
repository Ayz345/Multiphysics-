/**
 * Motion presets. Every screen takes its transitions from here so
 * that "reduce motion" collapses all of them to a 150 ms fade in one place.
 *
 * Forward: the card slides up and shrinks toward the sentence bar (it "flows
 * into a chip"); the next one rises from below. Back: the reverse, half time.
 */
import { useMemo } from "react";
import type { Target, TargetAndTransition, Transition, Variants } from "motion/react";
import { useSettings } from "../app/settings";
import { cardSpring, easeInOut, easeOut, motionTokens } from "./tokens";

export interface MotionPresets {
  reduce: boolean;
  /** use with custom={direction} */
  card: Variants;
  fade: { initial: Target; animate: TargetAndTransition; exit: TargetAndTransition; transition: Transition };
  pop: { initial: Target; animate: TargetAndTransition; exit: TargetAndTransition; transition: Transition };
  react: Transition;
  camera: Transition;
  station: Transition;
  layout: Transition;
}

const fast: Transition = { duration: motionTokens.reduced / 1000, ease: "linear" };

export function motionPresets(reduce: boolean): MotionPresets {
  if (reduce) {
    const fade = { initial: { opacity: 0 }, animate: { opacity: 1 }, exit: { opacity: 0 }, transition: fast };
    return {
      reduce,
      card: {
        enter: { opacity: 0 },
        center: { opacity: 1, transition: fast },
        exit: { opacity: 0, transition: fast },
      },
      fade,
      pop: fade,
      react: fast,
      camera: fast,
      station: fast,
      layout: fast,
    };
  }
  return {
    reduce,
    // The leaving card is mostly gone before the next one shows: its text fades in the first
    // 160 ms while it rises and shrinks toward the bar; the next card's text comes in after
    // that, rising from below. (Both faded together before, and mid-way two headings stood
    // over each other at full strength.) Back: the same, shorter.
    card: {
      enter: (dir: number) => ({ opacity: 0, y: dir < 0 ? -28 : 36, scale: 0.985 }),
      center: (dir: number) => ({
        opacity: 1,
        y: 0,
        scale: 1,
        transition: { ...cardSpring, opacity: { duration: 0.22, delay: dir < 0 ? 0.06 : 0.13, ease: easeOut } },
      }),
      exit: (dir: number) =>
        dir < 0
          ? { opacity: 0, y: 30, scale: 0.99, transition: { duration: 0.175, ease: easeOut, opacity: { duration: 0.1 } } }
          : { opacity: 0, y: -44, scale: 0.94, transition: { duration: 0.26, ease: [0.4, 0, 1, 1], opacity: { duration: 0.16, ease: "linear" } } },
    },
    fade: {
      initial: { opacity: 0 },
      animate: { opacity: 1 },
      exit: { opacity: 0 },
      transition: { duration: motionTokens.card / 1000, ease: easeOut },
    },
    pop: {
      initial: { opacity: 0, y: -6, scale: 0.98 },
      animate: { opacity: 1, y: 0, scale: 1 },
      exit: { opacity: 0, y: -4, scale: 0.99 },
      transition: cardSpring,
    },
    react: { duration: motionTokens.react / 1000, ease: easeOut },
    camera: { duration: motionTokens.camera / 1000, ease: easeInOut },
    station: { duration: motionTokens.station / 1000, ease: easeInOut },
    layout: { type: "spring", stiffness: 420, damping: 38 },
  };
}

export function useMotionPresets(): MotionPresets {
  const { reduceMotion } = useSettings();
  return useMemo(() => motionPresets(reduceMotion), [reduceMotion]);
}
