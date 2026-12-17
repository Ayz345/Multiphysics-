/**
 * The shell's strings added later (saving, opening a file, the drawer).
 * Keys start with "shell.". core.ts keeps the first ones.
 */
export const shell = {
  "shell.save.draft": "Saving into your drafts: {path}",
  "shell.save.file": "Saving into the file itself: {path}",
  "shell.save.copy": "A copy of {name}, saved into your drafts: {path}",
  "shell.save.copy_unsaved": "A copy of {name}: saved into your drafts at the first answer.",
  "shell.save.not_yet": "Saved into your drafts at the first answer.",
  "shell.save.nowhere": "Preview: changes are not saved.",
  "shell.save.saving": "Saving…",
  "shell.save.failed": "Not saved: {why}",

  "shell.open.prompt": "How shall we work on it?",
  "shell.open.why": "{name} is a study from elsewhere. A copy keeps that file exactly as it is.",
  "shell.open.copy": "Work on a copy",
  "shell.open.copy.hint": "Saved into your drafts; the file is never written.",
  "shell.open.edit": "Edit this file",
  "shell.open.edit.hint": "Every answer is saved into it.",
  "shell.open.opening": "Opening the copy",
  /* the title bar's This machine pill */
  "shell.machine.title": "This machine",
  "shell.machine.builtin": "{n} built-in methods",
  "shell.machine.builtin.one": "1 built-in method",
  "shell.machine.engines": "{found}/{total} outside engines",
  "shell.machine.state.found": "Found",
  "shell.machine.state.not_found": "Not found",
  "shell.machine.state.not_checked": "Not checked yet",
  "shell.machine.state.unusable": "Found, not usable as connected",
  "shell.machine.runs": "Where runs are kept",
  "shell.machine.page": "This machine page",
  "shell.drag": "Drag to turn",
} as const;