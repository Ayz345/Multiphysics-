/**
 * One-shot hand-offs between screens that need to know where the user came
 * from. Set by the leaving screen, read once by the next.
 */
export const handoff = {
  /** 0 -> A1: the white button turns into the text caret */
  morphToCaret: false,
  /** Answer -> All the data: where the Answer's All the data card stood; Explore's contents grow from it */
  allDataFrom: null as DOMRect | null,
};
