/**
 * Package "question": B1-B7 (B1.type, B2.quantity:*, B2.where:*, B2.reduce:*, B2.at:*, B2.more, B3.limit:*, B4.duration, B5.loads, B5.heat_loss, B6.have, B7.rigor).
 * Strings: i18n/en/question.ts and i18n/tr/question.ts.
 *
 * Every B card is one mounted screen (key "B"): the glass card of each question
 * slides inside it (QuestionScreen), and the four goal cards share one card.
 */
import type { ScreenDef } from "../types";
import { QuestionScreen, isQuestionCard } from "./QuestionScreen";

export const screens: ScreenDef[] = [{ key: "B", match: (cursor) => isQuestionCard(cursor), component: QuestionScreen }];
