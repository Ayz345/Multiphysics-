"""
g4interview.py - the System workspace as one guided flow.

The other two workspaces are tool panels: you know what you are doing and you go
to the page that does it. This one is a different job. A user arriving here does
not yet know what they want to describe, so a rail of six pages full of empty
tables tells them nothing - every screen looks like a form waiting to be filled
in by somebody who already knows the answer.

So this is a sequence instead. One question, in the middle of the screen, with
the reason it is being asked. Answer it and the next one arrives. The rail is
gone; the progress strip along the top is the only navigation, and it goes
backwards by clicking a step you have already done.

Three acts, and the strip is coloured by them:

    the system     what exists - substances, shapes, what fills what
    the question   what you want to know, and how sure you need to be
    the model      what that implies, one raised question at a time

Steps are computed, not listed. `_steps()` rebuilds the sequence from the study
every time, which is what lets the resolver's questions appear as steps of their
own: answer one, the model changes, and the remaining steps change with it. That
is the same rule the catalog runs on, surfaced one screen at a time rather than
as a page of open items.

Nothing here knows any physics. Every question, option and warning is read from
g4catalog through g4study.
"""

import os
import math
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import json

import g4catalog
import g4compile
import g4dialogs
import g4engine
import g4placement
import g4studytypes
import g4preview
import g4props
import g4runfile
import g4study
import g4sysui
import g4viewui
import g4viz
import theme

MODULE_VERSION = 13

# The card states come from the theme, so a repaint reaches them too.
HOVER = theme.HOVER
SELECTED_BG = theme.SELECT_BG

ACTS = [("system", "The system"), ("question", "The question"),
        ("model", "The model")]

ACT_COLOUR = {"system": theme.NEUTRAL, "question": theme.BEAM,
              "model": theme.POSITIVE}


class Step:
    """One screen: a question, and whatever answers it."""

    def __init__(self, id, act, question, hint="", build=None, wide=False,
                 cache=False, footer="Next", ready=None):
        self.id = id
        self.act = act
        self.question = question
        self.hint = hint
        self.build = build              # called with the frame to fill
        self.wide = wide                # a table step rather than a question
        self.cache = cache              # keep the built panel between visits
        self.footer = footer            # label on the advance button, or None
        self.ready = ready              # callable: may we advance yet


class Option(tk.Frame):
    """
    One answer, as a card you click.

    Deliberately large and clickable anywhere: the point of one question per
    screen is lost if the answer is a combobox the user has to go hunting in.
    """

    def __init__(self, parent, index, title, hint, command, selected=False,
                 fonts=None, compact=False):
        super().__init__(parent, bg=theme.PANEL_HI, highlightthickness=1,
                         highlightbackground=theme.BEAM if selected
                         else theme.HAIRLINE,
                         cursor="hand2")
        self.command = command
        self.selected = selected
        self.base = SELECTED_BG if selected else theme.PANEL_HI

        badge = tk.Label(self, text=str(index), bg=self.base,
                         fg=theme.BEAM if selected else theme.TEXT_FAINT,
                         font=fonts.step_no, width=3)
        badge.pack(side="left", fill="y", padx=(10, 2), pady=8)

        body = tk.Frame(self, bg=self.base)
        body.pack(side="left", fill="both", expand=True, padx=(4, 12), pady=8)

        name = tk.Label(body, text=title, bg=self.base, fg=theme.TEXT,
                        font=fonts.heading, anchor="w", justify="left")
        name.pack(fill="x")
        self.parts = [self, badge, body, name]
        if hint and not compact:
            note = tk.Label(body, text=hint, bg=self.base, fg=theme.TEXT_MUTED,
                            font=fonts.small, anchor="w", justify="left",
                            wraplength=560)
            note.pack(fill="x", pady=(2, 0))
            self.parts.append(note)

        self.configure(bg=self.base)
        for widget in self.parts:
            widget.bind("<Button-1>", lambda e: self.command())
            widget.bind("<Enter>", lambda e: self._paint(HOVER))
            widget.bind("<Leave>", lambda e: self._paint(self.base))

    def _paint(self, colour):
        for widget in self.parts:
            try:
                widget.configure(bg=colour)
            except tk.TclError:
                pass


class SystemFlow:
    """The whole System workspace: one page, many steps."""

    def __init__(self, app, spatial):
        self.app = app
        self.fonts = app.fonts
        self.spatial = spatial
        self.study = g4study.Study()
        # The geometry page changes a part's face names, and an engine holds a
        # face by its name: it asks here which engines there are, so that a
        # rename is carried through and a held face that went is said.
        try:
            spatial.engine_uses = lambda: self.study.engine_uses
        except AttributeError:
            pass                        # a stand-in with no room for it
        self.current = "welcome"
        self._index = 0
        self._panels = {}               # cached panels, by step id
        self._temp = []                 # panels rebuilt on every visit
        self._resolved = False
        self._value_var = None
        self._plan = None               # the compiled study, when it compiles
        self.result = None              # what the last run produced
        self._result_time = 0.0
        self._playing = False
        self._options = []              # (number, command) for the number keys

    # ==================================================================
    def spec(self):
        return self.spatial.spec

    def view(self):
        return g4catalog.SystemView(self.spec())

    # ==================================================================
    # The page
    # ==================================================================
    def page(self):
        page = tk.Frame(self.app.page_host, bg=theme.BG)
        page.place(relwidth=1, relheight=1)

        # -- the strip along the top is the only navigation -----------------
        top = tk.Frame(page, bg=theme.RAIL, height=64)
        top.pack(fill="x")
        top.pack_propagate(False)

        self.strip = tk.Canvas(top, bg=theme.RAIL, highlightthickness=0,
                               height=64)
        self.strip.pack(side="left", fill="both", expand=True, padx=(24, 12))
        self.strip.bind("<Button-1>", self._strip_click)
        self.strip.bind("<Configure>", lambda e: self._draw_strip(self._steps()))

        files = tk.Frame(top, bg=theme.RAIL)
        files.pack(side="right", padx=(0, 20))
        for label, command, colour in (
                # First, and in the accent colour, because it is the shortest
                # route through everything to its right: a paragraph of prose
                # answers most of these questions at once.
                ("Describe it in words", self._autofill, theme.BEAM),
                ("Open", self._open_study, theme.TEXT_MUTED),
                ("Save", self._save_study, theme.TEXT_MUTED)):
            button = tk.Label(files, text=label, bg=theme.RAIL,
                              fg=colour, font=self.fonts.small,
                              cursor="hand2", padx=8, pady=4)
            button.pack(side="left")
            button.bind("<Button-1>", lambda e, c=command: c())
            button.bind("<Enter>", lambda e, b=button: b.configure(fg=theme.TEXT))
            button.bind("<Leave>",
                        lambda e, b=button, c=colour: b.configure(fg=c))

        theme.hairline(page).pack(fill="x")

        # -- the card ------------------------------------------------------
        self.stage = tk.Frame(page, bg=theme.BG)
        self.stage.pack(fill="both", expand=True)
        self.stage.columnconfigure(0, weight=1)
        self.stage.columnconfigure(2, weight=1)
        self.stage.rowconfigure(0, weight=1)
        self.stage.rowconfigure(2, weight=1)

        self.card = tk.Frame(self.stage, bg=theme.PANEL, highlightthickness=1,
                             highlightbackground=theme.HAIRLINE)
        self.accent = tk.Frame(self.card, bg=theme.BEAM, height=3)
        self.accent.pack(fill="x")

        inner = tk.Frame(self.card, bg=theme.PANEL)
        inner.pack(fill="both", expand=True, padx=34, pady=(24, 20))
        self.inner = inner

        self.eyebrow = tk.Label(inner, text="", bg=theme.PANEL, fg=theme.BEAM,
                                font=self.fonts.small, anchor="w")
        self.eyebrow.pack(fill="x")
        self.question = tk.Label(inner, text="", bg=theme.PANEL, fg=theme.TEXT,
                                 font=(self.fonts.ui, 19, "bold"), anchor="w",
                                 justify="left")
        self.question.pack(fill="x", pady=(6, 0))
        self.hint = tk.Label(inner, text="", bg=theme.PANEL, fg=theme.TEXT_MUTED,
                             font=self.fonts.body, anchor="w", justify="left")
        self.hint.pack(fill="x", pady=(6, 0))

        self.body = tk.Frame(inner, bg=theme.PANEL)
        self.body.pack(fill="both", expand=True, pady=(18, 0))

        foot = tk.Frame(inner, bg=theme.PANEL)
        foot.pack(side="bottom", fill="x", pady=(16, 0), before=self.body)
        self.back = tk.Label(foot, text="< Back", bg=theme.PANEL,
                             fg=theme.TEXT_MUTED, font=self.fonts.body,
                             cursor="hand2")
        self.back.pack(side="left")
        self.back.bind("<Button-1>", lambda e: self._back())
        self.back.bind("<Enter>", lambda e: self.back.configure(fg=theme.TEXT))
        self.back.bind("<Leave>",
                       lambda e: self.back.configure(fg=theme.TEXT_MUTED))
        self.next_button = ttk.Button(foot, text="Next", style="Accent.TButton",
                                      command=self._next)
        self.next_button.pack(side="right")
        self.foot_note = tk.Label(foot, text="", bg=theme.PANEL,
                                  fg=theme.TEXT_FAINT, font=self.fonts.small)
        self.foot_note.pack(side="right", padx=(0, 14))

        page.on_show = self._render
        self.page_frame = page
        # The geometry panel is the spatial workspace's, and filling a body
        # there is what unblocks this step. Ask to be told when it changes.
        self.spatial.on_change = self._spatial_changed
        self.app.bind("<Return>", self._on_return, add="+")
        self.app.bind("<Key>", self._on_key, add="+")
        return page

    # ==================================================================
    # The sequence
    # ==================================================================
    def _steps(self):
        """
        Rebuilt from the study every time it is asked for.

        That is what lets an answer change the questions that follow it: the
        resolver's open items become steps, so answering one can remove the
        three that were only there to support it.
        """
        steps = [
            Step("welcome", "system", "What are you working on?",
                 "A name for this model. Everything else is worked out from "
                 "what you tell me next.",
                 build=self._build_welcome, footer="Start"),
            Step("molecules", "system", "What substances are involved?",
                 "A molecule is a formula, a density and a phase - the molar "
                 "mass and the elements follow. The library already has water, "
                 "metals, oxides, gases and the usual radiolysis products.",
                 build=self._build_molecules, wide=True, cache=True),
            Step("geometry", "system", "What shape is it, and what fills it?",
                 "Name each part, then fill it from your materials or the "
                 "library, or define one yourself - the transport and the "
                 "chemistry are both generated from what fills it.",
                 build=self._build_geometry, wide=True, cache=True,
                 ready=self._has_matter),
            Step("study_type", "question", "What kind of question is this?",
                 "Not what physics - what you are trying to find out. This "
                 "changes everything that follows.",
                 build=self._build_study_type, footer=None),
            Step("goals", "question", "What do you want to know?",
                 "In your own words. A goal that points at a limit becomes "
                 "pass/fail with a margin, which is usually what was wanted.",
                 build=self._build_goals, ready=lambda: bool(self.study.goals)),
            Step("rigor", "question", "How defensible does this need to be?",
                 "This moves every default underneath: which method gets "
                 "recommended, and how loudly the last page speaks.",
                 build=self._build_rigor, footer=None),
            Step("external", "question",
                 "Is anything acting on it from outside?",
                 "Conditions the system is under rather than physics it works "
                 "out: a pressure, a load, a heater, a beam. Setting one here "
                 "settles it - the app will stop asking where it comes from.",
                 build=self._build_external),
            Step("have", "question", "Do you already have anything?",
                 "Measurements, a datasheet, an operating log. This changes "
                 "the model rather than decorating it - a measured property is "
                 "not computed, and measurements make a fit possible.",
                 build=self._build_have),
        ]

        if self.study.goals and self._resolved:
            for index, hole in enumerate(self.study.open):
                steps.append(Step(
                    f"open:{index}", "model",
                    # A stated answer is kept as its file wrote it, and a file
                    # written by hand may hold the number without the wording.
                    # A field question's words are its page, not its title.
                    (f"{hole.quantity} in {hole.where} is not a field here"
                     if hole.kind == "field" else None)
                    or hole.question or self.study._state_question(
                        hole.quantity, hole.where),
                    self._hole_hint(hole),
                    build=lambda parent, h=hole: self._build_open(parent, h),
                    footer=None if hole.kind == "choice" else "Next"))

        steps.append(Step("review", "model", "This is what would run.",
                          "Worked out from your goals. Double-click anything to "
                          "change how it is computed.",
                          build=self._build_review, wide=True))
        if self.result is not None:
            steps.append(Step(
                "results", "model", "Here is what it did.",
                "The bodies and the traces on one clock - drag the time bar, or "
                "press Play. Anything a body is tinted by is read at that same "
                "instant.",
                build=self._build_results, wide=True, footer=None))
        steps.append(Step("contract", "model", "And this is what it will not "
                                               "tell you.",
                          "Every limit here is quoted from the method that was "
                          "chosen. Read it before believing a number.",
                          build=self._build_contract, wide=True, footer=None))
        return steps

    def _hole_hint(self, hole):
        bits = []
        if hole.why:
            bits.append(f"Asked because: {hole.why}.")
        if not hole.blocking:
            bits.append("Leave it at nothing and it stays zero.")
        return " ".join(bits)

    def _has_matter(self):
        return bool(self.view().filled())

    def _step(self, step_id=None):
        steps = self._steps()
        for index, step in enumerate(steps):
            if step.id == (step_id or self.current):
                self._index = index
                return step
        # The step vanished when an answer changed the model. Hold position.
        index = min(self._index, len(steps) - 1)
        self.current = steps[index].id
        return steps[index]

    # ==================================================================
    # Rendering
    # ==================================================================
    def _render(self):
        # The model act's steps are the resolver's output, so reaching it by any
        # route - Next, the progress strip, a reopened file - has to resolve
        # first or the steps that belong there will not exist yet.
        if (self.study.goals and not self._resolved
                and (self.current in ("review", "contract")
                     or self.current.startswith("open:"))):
            self._resolve()

        step = self._step()
        steps = self._steps()

        self.eyebrow.configure(
            text=dict(ACTS).get(step.act, "").upper() + "   ·   "
                 f"STEP {self._index + 1} OF {len(steps)}",
            fg=ACT_COLOUR.get(step.act, theme.BEAM))
        self.accent.configure(bg=ACT_COLOUR.get(step.act, theme.BEAM))
        self.question.configure(text=step.question,
                                wraplength=1000 if step.wide else 660)
        self.hint.configure(text=step.hint,
                            wraplength=1000 if step.wide else 660)

        self._layout(step)
        self._show_panel(step)
        self._update_gate(step)
        self.back.configure(text="" if self._index == 0 else "< Back")
        self._draw_strip(steps)

    def _update_gate(self, step=None):
        """
        Re-read whether the current step has been answered yet.

        Kept separate from _render because the panels that satisfy a gate - the
        geometry table most of all - belong to the spatial workspace and change
        from their own dialogs without the flow hearing about it. Left to
        _render alone the button would show whatever was true when the step was
        first drawn, which is wrong the moment a body is given a mixture.
        """
        step = step or self._step()
        blocked = step.ready is not None and not step.ready()
        if step.footer is None:
            self.next_button.pack_forget()
        else:
            self.next_button.pack(side="right")
            self.next_button.configure(text=step.footer)
            self.next_button.state(["disabled"] if blocked else ["!disabled"])
        self.foot_note.configure(text=self._foot_note(step, blocked))

    def _spatial_changed(self):
        """The bodies moved under us. Only the gate can have changed."""
        if getattr(self, "next_button", None) is None:
            return
        try:
            self._update_gate()
        except tk.TclError:                 # mid-teardown
            pass

    def _foot_note(self, step, blocked):
        if blocked and step.id == "geometry":
            return "Give at least one body a mixture to go on"
        if blocked and step.id == "goals":
            return "Add at least one thing you want to know"
        if step.footer is None:
            return "Pick one to carry on"
        return ""

    def _layout(self, step):
        width = 1120 if step.wide else 780
        self.stage.columnconfigure(1, minsize=width, weight=1 if step.wide else 0)
        self.stage.rowconfigure(0, weight=0 if step.wide else 1)
        self.stage.rowconfigure(1, weight=1 if step.wide else 0)
        self.stage.rowconfigure(2, weight=0 if step.wide else 1)
        self.card.grid(row=1, column=1, sticky="nsew" if step.wide else "n",
                       pady=(28 if step.wide else 40, 28))
        if not step.wide:
            # A card sized only by its content jumps around between steps;
            # a spacer of the intended width keeps it still.
            if not hasattr(self, "_spacer"):
                self._spacer = tk.Frame(self.inner, bg=theme.PANEL, height=1)
            self._spacer.configure(width=width - 70)
            self._spacer.pack(fill="none", side="bottom")
        elif hasattr(self, "_spacer"):
            self._spacer.pack_forget()

    def _show_panel(self, step):
        for panel in self._temp:
            panel.destroy()
        self._temp = []
        self._options = []
        for panel in self._panels.values():
            panel.pack_forget()

        if step.cache and step.id in self._panels:
            panel = self._panels[step.id]
        else:
            panel = tk.Frame(self.body, bg=theme.PANEL)
            if step.build:
                step.build(panel)
            if step.cache:
                self._panels[step.id] = panel
            else:
                self._temp.append(panel)
        panel.pack(fill="both", expand=True)

    def _draw_strip(self, steps):
        canvas = self.strip
        canvas.delete("all")
        width = canvas.winfo_width() or 900
        count = max(len(steps), 1)
        gap = 4
        segment = max((width - gap * (count - 1)) / count, 6)
        self._strip_hits = []
        for index, step in enumerate(steps):
            x0 = index * (segment + gap)
            x1 = x0 + segment
            if index < self._index:
                colour = ACT_COLOUR.get(step.act, theme.BEAM)
            elif index == self._index:
                colour = theme.TEXT
            else:
                colour = theme.HAIRLINE
            canvas.create_rectangle(x0, 26, x1, 32, fill=colour, outline="")
            self._strip_hits.append((x0, x1, step.id, index))

        current = steps[min(self._index, count - 1)]
        canvas.create_text(0, 44, anchor="nw", fill=theme.TEXT_MUTED,
                           font=self.fonts.small,
                           text=dict(ACTS).get(current.act, ""))
        canvas.create_text(width, 44, anchor="ne", fill=theme.TEXT_FAINT,
                           font=self.fonts.data_sm,
                           text=f"{self._index + 1} / {count}")

    def _strip_click(self, event):
        for x0, x1, step_id, index in getattr(self, "_strip_hits", []):
            if x0 <= event.x <= x1 and index <= self._index:
                self.current = step_id
                self._render()
                return

    # ==================================================================
    # Moving
    # ==================================================================
    def _next(self):
        step = self._step()
        if step.ready is not None and not step.ready():
            return
        if step.id == "external":
            self._read_external()
        if step.id == "have" and not self._resolved:
            self._resolve()
        steps = self._steps()
        target = min(self._index + 1, len(steps) - 1)
        self.current = steps[target].id
        self._render()

    def _back(self):
        if self._index == 0:
            return
        steps = self._steps()
        self.current = steps[self._index - 1].id
        self._render()

    def _advance_after_choice(self):
        """A picked option moves on by itself - that is the whole point."""
        self.app.after(140, self._next)

    def _on_return(self, _event=None):
        if self.app.section != "system":
            return
        step = self._step()
        if step.footer is not None:
            self._next()

    def _on_key(self, event):
        """
        Number keys pick an option, the way they would in a paper test.

        Skipped while the focus is in a field, or the digits a user is typing
        into an entry would start answering questions behind them.
        """
        if self.app.section != "system" or not event.char.isdigit():
            return
        focus = self.app.focus_get()
        if isinstance(focus, (ttk.Entry, tk.Entry, tk.Text, ttk.Combobox)):
            return
        wanted = int(event.char)
        for number, command in self._options:
            if number == wanted:
                command()
                return

    # ==================================================================
    # Steps: the system
    # ==================================================================
    def _build_welcome(self, parent):
        self.title_var = tk.StringVar(value=self.study.title)
        entry = ttk.Entry(parent, textvariable=self.title_var, width=44,
                          font=(self.fonts.ui, 13))
        entry.pack(anchor="w", pady=(0, 10))
        entry.bind("<FocusOut>", lambda e: self._read_title())
        entry.focus_set()
        tk.Label(parent,
                 text="This workspace asks what the system becomes: transport, "
                      "chemistry, heat, diffusion and damage on one clock.",
                 bg=theme.PANEL, fg=theme.TEXT_MUTED, font=self.fonts.body,
                 wraplength=680, justify="left", anchor="w").pack(fill="x")

    def _read_title(self):
        self.study.title = self.title_var.get().strip() or "Untitled study"

    def _build_molecules(self, parent):
        self.spatial.build_molecules(parent)

    def _build_geometry(self, parent):
        self.spatial.build_geometry(parent, with_files=False)

    # ==================================================================
    # Steps: the question
    # ==================================================================
    def _build_study_type(self, parent):
        grid = tk.Frame(parent, bg=theme.PANEL)
        grid.pack(fill="both", expand=True)
        grid.columnconfigure(0, weight=1, uniform="c")
        grid.columnconfigure(1, weight=1, uniform="c")
        for index, spec in enumerate(g4catalog.STUDY_TYPES):
            command = lambda s=spec: self._pick_type(s)
            self._options.append((index + 1, command))
            option = Option(grid, index + 1, spec.label, spec.says,
                            command=command,
                            selected=(spec.id == self.study.study_type),
                            fonts=self.fonts, compact=True)
            option.grid(row=index // 2, column=index % 2, sticky="ew",
                        padx=(0, 8) if index % 2 == 0 else (8, 0), pady=3)

    def _pick_type(self, spec):
        self.study.study_type = spec.id
        self._resolved = False
        self._advance_after_choice()

    def _build_rigor(self, parent):
        for index, (key, label) in enumerate(g4catalog.RIGOR_LEVELS):
            head, _, tail = label.partition(" - ")
            command = lambda k=key: self._pick_rigor(k)
            self._options.append((index + 1, command))
            Option(parent, index + 1, head, tail, command=command,
                   selected=(key == self.study.rigor),
                   fonts=self.fonts).pack(fill="x", pady=4)

    def _pick_rigor(self, key):
        self.study.rigor = key
        self._resolved = False
        self._advance_after_choice()

    def _build_goals(self, parent):
        bar = tk.Frame(parent, bg=theme.PANEL)
        bar.pack(fill="x", pady=(0, 10))
        ttk.Button(bar, text="Add something to find out",
                   style="Accent.TButton", command=self._add_goal).pack(side="left")
        ttk.Button(bar, text="Edit", style="Small.TButton",
                   command=self._edit_goal).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="Remove", style="Small.TButton",
                   command=self._remove_goal).pack(side="left", padx=(8, 0))
        tk.Label(bar, text="One is enough to carry on.", bg=theme.PANEL,
                 fg=theme.TEXT_FAINT, font=self.fonts.small).pack(side="left",
                                                                  padx=(14, 0))

        self.goal_tree = ttk.Treeview(parent, columns=("where", "against"),
                                      show="tree headings", selectmode="browse",
                                      height=6)
        self.goal_tree.heading("#0", text="What you asked")
        self.goal_tree.heading("where", text="Where")
        self.goal_tree.heading("against", text="Counts as bad when")
        self.goal_tree.column("#0", width=300)
        self.goal_tree.column("where", width=130)
        self.goal_tree.column("against", width=250)
        self.goal_tree.pack(fill="both", expand=True)
        self.goal_tree.bind("<Double-Button-1>", lambda e: self._edit_goal())
        self._refresh_goals()

    def _refresh_goals(self):
        tree = getattr(self, "goal_tree", None)
        if tree is None or not tree.winfo_exists():
            return
        tree.delete(*tree.get_children())
        for goal in self.study.goals:
            # The limit that judges it (stage 7b, M1c: g4study.goal_limit).
            crit = g4study.goal_limit(goal).judged
            tree.insert("", "end", text=goal.ask or goal.describe(),
                        values=(", ".join(goal.where) or "anywhere",
                                crit.describe() if crit else "-"))

    def _selected_goal(self):
        selection = self.goal_tree.selection()
        if not selection:
            return None
        index = self.goal_tree.index(selection[0])
        return self.study.goals[index] if index < len(self.study.goals) else None

    def _add_goal(self):
        dialog = GoalDialog(self.app, self.view(), None, spec=self.spec())
        self.app.wait_window(dialog)
        if dialog.result:
            dialog.result.id = self.study.next_goal_id()
            self.study.goals.append(dialog.result)
            self._changed()

    def _edit_goal(self):
        goal = self._selected_goal()
        if goal is None:
            return
        dialog = GoalDialog(self.app, self.view(), goal, spec=self.spec())
        self.app.wait_window(dialog)
        if dialog.result:
            dialog.result.id = goal.id
            self.study.goals[self.study.goals.index(goal)] = dialog.result
            self._changed()

    def _remove_goal(self):
        goal = self._selected_goal()
        if goal is not None:
            self.study.goals.remove(goal)
            self._changed()

    def _changed(self):
        self._resolved = False
        self._refresh_goals()
        self._render()

    def _build_have(self, parent):
        bar = tk.Frame(parent, bg=theme.PANEL)
        bar.pack(fill="x", pady=(0, 10))
        ttk.Button(bar, text="Add something I have", style="Accent.TButton",
                   command=self._add_have).pack(side="left")
        ttk.Button(bar, text="Remove", style="Small.TButton",
                   command=self._remove_have).pack(side="left", padx=(8, 0))
        tk.Label(bar, text="Nothing? Press Next.", bg=theme.PANEL,
                 fg=theme.TEXT_FAINT, font=self.fonts.small).pack(side="left",
                                                                  padx=(14, 0))
        self.have_tree = ttk.Treeview(parent, columns=("detail",),
                                      show="tree headings", selectmode="browse",
                                      height=5)
        self.have_tree.heading("#0", text="Kind")
        self.have_tree.heading("detail", text="What it is")
        self.have_tree.column("#0", width=250)
        self.have_tree.column("detail", width=420)
        self.have_tree.pack(fill="both", expand=True)
        self._refresh_have()

    def _refresh_have(self):
        tree = getattr(self, "have_tree", None)
        if tree is None or not tree.winfo_exists():
            return
        tree.delete(*tree.get_children())
        for item in self.study.have:
            tree.insert("", "end",
                        text=dict(g4study.Have.KINDS).get(item.kind, item.kind),
                        values=(item.describe(),))

    def _add_have(self):
        dialog = HaveDialog(self.app, self.view())
        self.app.wait_window(dialog)
        if dialog.result:
            self.study.have.append(dialog.result)
            self._refresh_have()

    def _remove_have(self):
        selection = self.have_tree.selection()
        if selection:
            index = self.have_tree.index(selection[0])
            if index < len(self.study.have):
                del self.study.have[index]
                self._refresh_have()


    # ==================================================================
    # What is being done to it
    # ==================================================================
    def _build_external(self, parent):
        """
        The conditions the system is under, as opposed to the physics in it.

        Offered as a list with the values already filled in, because almost
        every model has an ambient pressure and nobody should have to go
        hunting for where to say so. Ticking one settles the question for good:
        an effect you have set owns its quantity, so the app stops asking where
        it comes from.
        """
        view = self.view()
        bodies = [r for r in view.filled()] or view.regions
        existing = {a.load: a for a in self.study.loads}

        tk.Label(parent, text="Everything here is something done to the system "
                              "from outside, rather than something it works out "
                              "for itself. Leave the ones that do not apply - "
                              "ticking none of them is a perfectly good answer, "
                              "and the values already filled in are ordinary "
                              "ones you can take as they are.",
                 bg=theme.PANEL, fg=theme.TEXT_MUTED, font=self.fonts.small,
                 wraplength=1020, justify="left", anchor="w").pack(fill="x",
                                                                   pady=(0, 8))

        canvas = tk.Canvas(parent, bg=theme.PANEL, highlightthickness=0)
        scroll = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=theme.PANEL)
        inner.bind("<Configure>", lambda e: canvas.configure(
            scrollregion=canvas.bbox("all")))
        window = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfigure(window, width=e.width))
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        self.load_rows = {}
        offered = []
        for entry in g4catalog.LOADS:
            if not any(g4catalog.applies(entry.applies_when, r, view)
                       for r in bodies):
                continue
            offered.append(entry)

        for entry in offered:
            row = tk.Frame(inner, bg=theme.PANEL_HI, highlightthickness=1,
                           highlightbackground=theme.HAIRLINE)
            row.pack(fill="x", pady=3)

            on = tk.BooleanVar(value=(entry.id in existing) or entry.common)
            value = tk.StringVar(
                value=("%g" % existing[entry.id].amount()) if entry.id in existing
                else ("%g" % entry.default))

            head = tk.Frame(row, bg=theme.PANEL_HI)
            head.pack(fill="x", padx=10, pady=(7, 0))
            ttk.Checkbutton(head, text=entry.question, variable=on,
                            style="Card.TCheckbutton",
                            command=self._read_external).pack(side="left")
            tk.Label(head, text=entry.unit, bg=theme.PANEL_HI,
                     fg=theme.TEXT_MUTED, font=self.fonts.small).pack(side="right")
            box = ttk.Entry(head, textvariable=value, width=13,
                            style="Data.TEntry")
            box.pack(side="right", padx=(8, 6))
            box.bind("<FocusOut>", lambda e: self._read_external())

            if entry.note:
                tk.Label(row, text=entry.note, bg=theme.PANEL_HI,
                         fg=theme.TEXT_MUTED, font=self.fonts.small,
                         wraplength=900, justify="left",
                         anchor="w").pack(fill="x", padx=34, pady=(1, 0))

            if entry.typical:
                chips = tk.Frame(row, bg=theme.PANEL_HI)
                chips.pack(fill="x", padx=34, pady=(3, 7))
                for label, amount in entry.typical:
                    chip = tk.Label(chips, text=label, bg=theme.PANEL,
                                    fg=theme.BEAM, font=self.fonts.small,
                                    padx=7, pady=2, cursor="hand2")
                    chip.pack(side="left", padx=(0, 6))
                    chip.bind("<Button-1>",
                              lambda e, v=value, a=amount, o=on: (
                                  v.set("%g" % a), o.set(True),
                                  self._read_external()))
            else:
                tk.Frame(row, bg=theme.PANEL_HI, height=6).pack()

            self.load_rows[entry.id] = (on, value)

    def _read_external(self):
        """Pull the ticked effects back into the study."""
        if not hasattr(self, "load_rows"):
            return
        loads = []
        for load_id, (on, value) in self.load_rows.items():
            if not on.get():
                continue
            try:
                amount = float(value.get())
            except ValueError:
                continue
            loads.append(g4study.Applied(load=load_id, value=amount))
        self.study.loads = loads
        self._resolved = False
        self._plan = None

    # ==================================================================
    # Steps: the model
    # ==================================================================
    def plan(self, rebuild=False):
        """Compile the study, and keep the answer until something changes."""
        if self._plan is None or rebuild:
            self._plan = g4compile.compile_study(self.study, self.spec(),
                                                 self.app.config_data)
        return self._plan

    def _resolve(self):
        self._plan = None
        try:
            self.study.resolve(self.view())
            self._resolved = True
        except Exception as e:              # a catalog bug, not a user error
            messagebox.showerror(
                "Working out what to run",
                "Something went wrong while turning your goals into a model:"
                "\n\n  %s\n\nGoing back a step and changing the last answer "
                "is usually enough." % e, parent=self.app)

    def _build_open(self, parent, hole):
        if hole.kind == "field":
            self._build_field_question(parent, hole)
            return
        if hole.kind == "choice":
            nothing = lambda: self._answer(hole, "none")
            self._options.append((0, nothing))
            Option(parent, 0, "Nothing - leave it at zero",
                   "Legitimate, and often right. It stays out of the model.",
                   command=nothing,
                   selected=(hole.answer == "none"), fonts=self.fonts).pack(
                fill="x", pady=3)
            for index, (cap_id, method_id, label) in enumerate(hole.options):
                key = f"{cap_id}/{method_id}"
                head, _, tail = label.partition(" - ")
                command = lambda k=key: self._answer(hole, k)
                self._options.append((index + 1, command))
                Option(parent, index + 1, tail or head,
                       self._option_hint(cap_id, method_id),
                       command=command,
                       selected=(hole.answer == key or
                                 (hole.answer is None and hole.provisional == key)),
                       fonts=self.fonts).pack(fill="x", pady=3)

        row = tk.Frame(parent, bg=theme.PANEL)
        row.pack(fill="x", pady=(12, 0))
        spec = g4catalog.quantity(hole.quantity)
        unit = f" ({spec.unit})" if spec and spec.unit else ""
        tk.Label(row, text=f"Or state a value{unit}", bg=theme.PANEL,
                 fg=theme.TEXT_MUTED, font=self.fonts.body).pack(side="left")
        self._value_var = tk.StringVar(
            value="" if hole.answer is None or isinstance(hole.answer, str)
            else str(hole.answer))
        entry = ttk.Entry(row, textvariable=self._value_var, width=14,
                          style="Data.TEntry")
        entry.pack(side="left", padx=(10, 0))
        ttk.Button(row, text="Use it", style="Small.TButton",
                   command=lambda: self._answer_value(hole)).pack(side="left",
                                                                  padx=(8, 0))
        tk.Label(parent,
                 text="A stated value has no transport behind it. It is exactly "
                      "as good as your estimate, and the last page will say so.",
                 bg=theme.PANEL, fg=theme.TEXT_FAINT, font=self.fonts.small,
                 wraplength=640, justify="left", anchor="w").pack(fill="x",
                                                                  pady=(8, 0))

    def _build_field_question(self, parent, hole):
        """A goal's number of a field that nothing here answers as a field
        (stage 7). Not answered on this page: what answers it is the
        model's to change - a method solved in space for the body, or an
        engine - or the goal's to ask differently. So it says what would, and
        where to change it."""
        tk.Label(parent, text=hole.question, bg=theme.PANEL, fg=theme.TEXT,
                 font=self.fonts.body, wraplength=640, justify="left",
                 anchor="w").pack(fill="x", pady=(0, 8))
        for cap_id, method_id, label in hole.options:
            head, _, tail = label.partition(" - ")
            tk.Label(parent, text=f"  {tail or head}  ({head})",
                     bg=theme.PANEL, fg=theme.TEXT_MUTED, font=self.fonts.body,
                     wraplength=640, justify="left", anchor="w").pack(fill="x")
            hint = self._option_hint(cap_id, method_id)
            if hint:
                tk.Label(parent, text=f"    {hint}", bg=theme.PANEL,
                         fg=theme.TEXT_FAINT, font=self.fonts.small,
                         wraplength=620, justify="left", anchor="w").pack(
                    fill="x", pady=(0, 4))
        tk.Label(parent,
                 text="Change how it is computed on the last page (double-click "
                      "it), add the engine to the study, or take the rule off "
                      "the goal. Until then the goal cannot be answered as it "
                      "is asked.",
                 bg=theme.PANEL, fg=theme.TEXT_FAINT, font=self.fonts.small,
                 wraplength=640, justify="left", anchor="w").pack(fill="x",
                                                                  pady=(8, 0))

    def _option_hint(self, cap_id, method_id):
        cap = g4catalog.capability(cap_id)
        method = cap.method(method_id) if cap else None
        if method is None:
            return ""
        bits = [f"{method.tier}, {method.cost}."]
        if method.limits:
            bits.append(method.limits)
        if not method.ready():
            bits.append("Not built yet - it is described here, but "
                        "nothing can work it out.")
        return " ".join(bits)

    def _answer(self, hole, value):
        hole.answer = value
        self._resolve()
        self._advance_after_choice()

    def _answer_value(self, hole):
        text = self._value_var.get().strip()
        if not text:
            return
        try:
            hole.answer = float(text)
        except ValueError:
            messagebox.showerror(
                "Stating a value",
                "%r is not a number. Type a plain figure such as 2.5, or 2.5e3 "
                "for larger ones - no units, they are shown beside the box."
                % text, parent=self.app)
            return
        self._resolve()
        self._next()

    def _build_review(self, parent):
        if not self._resolved:
            self._resolve()

        bar = tk.Frame(parent, bg=theme.PANEL)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Button(bar, text="Add a phenomenon", style="Small.TButton",
                   command=self._add_phenomenon).pack(side="left")
        self.vary_button = ttk.Button(bar, text="Choose what varies",
                                      style="Small.TButton", command=self._edit_vary)
        self.vary_button.pack(side="left", padx=(8, 0))
        if not self.study.needs_vary():
            self.vary_button.state(["disabled"])
        # What Geant4 is handed, when the plan has it as an engine: the
        # physics list, the world, the beam and the particles killed - settings
        # only the Geant4 project pages set before track S (S2b).
        if self._uses_geant4():
            ttk.Button(bar, text="Geant4 settings...", style="Small.TButton",
                       command=self._geant4_settings).pack(side="left", padx=(8, 0))
            # What the beam fires decides the transport's whole answer, so it
            # is said where the plan is read (track S, review 1, S1).
            self.geant4_line = ttk.Label(bar, text=self._geant4_line(),
                                         style="Muted.TLabel")
            self.geant4_line.pack(side="left", padx=(12, 0))
        # A body nothing fills is said before a run: "not chosen yet" and
        # "vacuum on purpose" are the same bytes in the file (piece 2, Gate's C6).
        empty = self._empty_line()
        self.empty_line = ttk.Label(parent, text=empty, style="Muted.TLabel",
                                    foreground=theme.POSITIVE, wraplength=1000,
                                    justify="left")
        if empty:
            self.empty_line.pack(fill="x", pady=(0, 8))

        self.domain_tree = ttk.Treeview(parent, columns=("where", "cost", "state"),
                                        show="tree headings", selectmode="browse",
                                        height=8)
        for key, title, width in (("#0", "What", 380), ("where", "Where", 150),
                                  ("cost", "Cost", 80), ("state", "Can it run", 100)):
            self.domain_tree.heading(key, text=title)
            self.domain_tree.column(key, width=width)
        self.domain_tree.tag_configure("planned", foreground=theme.POSITIVE)
        self.domain_tree.pack(fill="both", expand=True)
        self.domain_tree.bind("<Double-Button-1>", lambda e: self._change_method())

        tk.Label(parent, text="HOW THE NUMBERS FLOW", bg=theme.PANEL,
                 fg=theme.TEXT_MUTED, font=self.fonts.label,
                 anchor="w").pack(fill="x", pady=(14, 2))
        self.coupling_tree = ttk.Treeview(parent,
                                          columns=("source", "target", "cadence"),
                                          show="tree headings", selectmode="none",
                                          height=6)
        for key, title, width in (("#0", "Quantity", 220), ("source", "From", 240),
                                  ("target", "To", 220),
                                  ("cadence", "How often", 240)):
            self.coupling_tree.heading(key, text=title)
            self.coupling_tree.column(key, width=width)
        self.coupling_tree.pack(fill="x")
        self._refresh_review()

    def _uses_geant4(self):
        """Whether the plan has Geant4 as an engine: a method that names it,
        or an engine use of it."""
        for domain in self.study.domains:
            capability = g4catalog.capability(domain.capability)
            method = capability.method(domain.method) if capability else None
            if method is not None and getattr(method, "engine", None) == "geant4":
                return True
        return any(use.engine == "geant4" for use in self.study.engine_uses)

    def _empty_line(self):
        """Which bodies nothing fills, and what that means for a run; "" if
        every body is filled. The system model works only on bodies with
        matter (SystemSpec.active_regions); Geant4 transports through the
        rest as their volume's material - vacuum for an empty body. Since
        stage 7b's cut (696ff03) an empty body inside a filled one is a cavity
        of it, as in Geant4: its space is not the mother's matter either."""
        empty = [r for r in self.spec().region_list() if not r.mixture]
        if not empty:
            return ""
        vacuum = [r.name for r in empty if r.volume.get("material") in (None, "", "G4_Galactic")]
        other = [f"{r.name} as {r.volume['material']}" for r in empty
                 if r.volume.get("material") not in (None, "", "G4_Galactic")]
        words = (f"Empty: {', '.join(r.name for r in empty)}. Nothing is worked out "
                 "inside them: no heat, chemistry or dose is kept there.")
        if vacuum:
            words += f" Geant4 transports through {', '.join(vacuum)} as vacuum."
        if other:
            words += (f" Geant4 transports {', '.join(other)}, a material set before "
                      "fillings were chosen.")
        return words

    def _geant4_line(self):
        """What the Geant4 engine fires and with which physics list. The
        particle is an engine use's own where the study states one, otherwise
        the configuration's source - what the Geant4 settings set. The model's
        beam is not named: it reaches an engine only through SystemSpec.build,
        which g4compile never calls (track S, review 2, T1)."""
        config = self.app.config_data
        stated = sorted({p for p in [u.params.get("particle", "")
                                     for u in self.study.engine_uses
                                     if u.engine == "geant4"]
                         if str(p).strip()})
        particle = ", ".join(stated) or config.get("source", {}).get("particle", "") or "?"
        return (f"Geant4 fires {particle}, physics list "
                f"{config.get('physics_list') or '?'}")

    def _geant4_settings(self):
        dialog = g4dialogs.Geant4SettingsDialog(self.app, self.app.config_data)
        self.app.wait_window(dialog)
        if dialog.result:
            self._plan = None
            line = getattr(self, "geant4_line", None)
            if line is not None and line.winfo_exists():
                line.configure(text=self._geant4_line())
            # The window's status counts what this changed; a test's bare window has none.
            if hasattr(self.app, "_refresh_status"):
                self.app._refresh_status()
            filled = dialog.filled_labels()
            self.app._log_write("Geant4 settings changed: physics list "
                                f"{self.app.config_data.get('physics_list')}."
                                + (" Not in the study, so taken from the defaults: "
                                   + ", ".join(filled) + "." if filled else ""), "ok")

    def _refresh_review(self):
        tree = getattr(self, "domain_tree", None)
        if tree is None or not tree.winfo_exists():
            return
        tree.delete(*tree.get_children())
        for row in self.study.will_run():
            tree.insert("", "end", text=row["what"],
                        values=(row["where"], row["cost"],
                                row.get("status", "yes" if row["ready"] else "not built yet")),
                        tags=() if row["ready"] else ("planned",))
        tree = self.coupling_tree
        tree.delete(*tree.get_children())
        for coupling in self.study.couplings:
            where = ("" if coupling.where == g4study.GLOBAL
                     else f"  ({coupling.where})")
            tree.insert("", "end", text=coupling.quantity + where,
                        values=(g4study._short(coupling.source),
                                g4study._short(coupling.target),
                                coupling.CADENCE.get(coupling.cadence,
                                                     coupling.cadence)))

    def _run_targets(self):
        return list(self.study.domains) + list(self.study.engine_uses)

    def _change_method(self):
        selection = self.domain_tree.selection()
        if not selection:
            return
        index = self.domain_tree.index(selection[0])
        targets = self._run_targets()
        if index >= len(targets):
            return
        target = targets[index]
        if isinstance(target, g4study.EngineUse):
            dialog = UsageDialog(self.app, target, self.spec())
            self.app.wait_window(dialog)
            if dialog.result and (dialog.result, dialog.params) != (
                    target.usage, target.params):
                target.usage = dialog.result
                target.params = dialog.params
                # Chosen, so kept: the next re-resolve used to put back the
                # usage and connection the catalogue would pick. OK on what
                # was already there chooses nothing.
                target.pinned = True
        else:
            dialog = MethodDialog(self.app, target)
            self.app.wait_window(dialog)
            if dialog.result:
                target.method = dialog.result
                target.pinned = True
                method = target.spec()
                # Seed anything the new method declares and has no value for,
                # then keep everything else. This used to rebuild the dict from
                # the declared list alone, which silently discarded every
                # constant the catalog did not know about - so a study written
                # in Python lost its physics by being opened.
                settled = dict(target.params)
                settled.update(dialog.params)
                for spec in (method.params if method else []):
                    settled.setdefault(spec.name, spec.default)
                target.params = settled
                self._resolve()
        self._refresh_review()

    def _add_phenomenon(self):
        dialog = PhenomenonDialog(self.app, self.study, self.view())
        self.app.wait_window(dialog)
        if dialog.result:
            cap, where = dialog.result
            existing = self.study.domain(cap.id)
            if existing is None:
                method = next((m for m in cap.methods if m.ready()),
                              cap.methods[0])
                self.study.domains.append(g4study.Domain(
                    capability=cap.id, method=method.id, where=where,
                    params={p.name: p.default for p in method.params},
                    why="you asked for it", pinned=True))
            else:
                existing.where, existing.pinned = where, True
            self._resolve()
            self._refresh_review()

    def _edit_vary(self):
        dialog = VaryDialog(self.app, self.study)
        self.app.wait_window(dialog)
        self._refresh_review()

    # -- the contract --------------------------------------------------------
    def _build_contract(self, parent):
        if not self._resolved:
            self._resolve()

        split = tk.Frame(parent, bg=theme.PANEL)
        split.pack(fill="both", expand=True)

        left = tk.Frame(split, bg=theme.PANEL)
        left.pack(side="left", fill="both", expand=True)

        self.contract = tk.Text(left, wrap="word", height=16)
        theme.style_text(self.contract, self.fonts)
        scroll = ttk.Scrollbar(left, orient="vertical",
                               command=self.contract.yview)
        self.contract.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.contract.pack(side="left", fill="both", expand=True)
        for tag, colour, font in (("h", theme.BEAM, self.fonts.heading),
                                  ("ok", theme.NEUTRAL, self.fonts.log),
                                  ("warn", theme.POSITIVE, self.fonts.log),
                                  ("bad", theme.DANGER, self.fonts.log),
                                  ("dim", theme.TEXT_MUTED, self.fonts.log)):
            self.contract.tag_configure(tag, foreground=colour, font=font)

        right = tk.Frame(split, bg=theme.PANEL, width=360)
        right.pack(side="left", fill="y", padx=(18, 0))
        right.pack_propagate(False)

        # Reserve the actions before allocating the remaining height to settings.
        actions = tk.Frame(right, bg=theme.PANEL)
        actions.pack(side="bottom", fill="x", pady=(10, 0))
        self.run_button = ttk.Button(actions, text="Run", style="Go.TButton",
                                     command=self._run)
        self.run_button.pack(side="left")
        ttk.Button(actions, text="Save study", style="Small.TButton",
                   command=self._save_study).pack(side="right")
        # A run saved earlier, read back as the run it was (stage 7b, M1d).
        self.open_saved_button = ttk.Button(actions, text="Open a saved run...",
                                            style="Small.TButton",
                                            command=self._open_saved_run)
        self.open_saved_button.pack(side="right", padx=(0, 6))
        settings = tk.Frame(right, bg=theme.PANEL)
        settings.pack(fill="both", expand=True)
        self.clock_canvas = tk.Canvas(settings, bg=theme.PANEL,
                                      highlightthickness=0, width=340)
        clock_scroll = ttk.Scrollbar(settings, orient="vertical",
                                     command=self.clock_canvas.yview)
        clock_scroll.pack(side="right", fill="y")
        self.clock_canvas.pack(side="left", fill="both", expand=True)
        self.clock_canvas.configure(yscrollcommand=clock_scroll.set)
        self.clock_frame = tk.Frame(self.clock_canvas, bg=theme.PANEL)
        clock_window = self.clock_canvas.create_window(
            (0, 0), window=self.clock_frame, anchor="nw")
        self._clock_window = clock_window
        self.clock_frame.bind('<Configure>', lambda event:
            self.clock_canvas.configure(scrollregion=self.clock_canvas.bbox('all')))
        self.clock_canvas.bind('<Configure>', lambda event:
            self.clock_canvas.itemconfigure(clock_window, width=event.width))
        tk.Label(self.clock_frame, text="THE CLOCK", bg=theme.PANEL,
                 fg=theme.TEXT_MUTED, font=self.fonts.label,
                 anchor="w").pack(fill="x")
        self.clock_vars = {}
        for key, label in (("t_end", "Run for (s)"), ("dt", "Macro step (s)"),
                           ("output_every", "Record every (s)")):
            row = tk.Frame(self.clock_frame, bg=theme.PANEL)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=label, bg=theme.PANEL, fg=theme.TEXT_MUTED,
                     font=self.fonts.small, width=18, anchor="w").pack(side="left")
            var = tk.StringVar(value=str(self.study.schedule.get(key, 0.0)))
            self.clock_vars[key] = var
            entry = ttk.Entry(row, textvariable=var, width=11, style="Data.TEntry")
            entry.pack(side="left")
            entry.bind("<FocusOut>", lambda e: self._read_clock())

        tk.Label(self.clock_frame,
                 text="Run for is how much time the system lives through - "
                      "seconds, so a year is 3.16e7. The macro step is how "
                      "often anything outside the model is asked again: an "
                      "engine, or a body that moves. Everything inside is "
                      "integrated far more finely than that, on its own. "
                      "Record every is how often a value is kept for the plots.",
                 bg=theme.PANEL, fg=theme.TEXT_FAINT, font=self.fonts.small,
                 wraplength=280, justify="left",
                 anchor="w").pack(fill="x", pady=(6, 0))

        row = tk.Frame(self.clock_frame, bg=theme.PANEL)
        row.pack(fill="x", pady=(6, 0))
        tk.Label(row, text="Integrator", bg=theme.PANEL, fg=theme.TEXT_MUTED,
                 font=self.fonts.small, width=18, anchor="w").pack(side="left")
        self.integrator_var = tk.StringVar(value=self.study.schedule["integrator"])
        combo = ttk.Combobox(row, textvariable=self.integrator_var, width=9,
                             values=["ros2", "rk45", "rk4"], state="readonly")
        combo.pack(side="left")
        combo.bind("<<ComboboxSelected>>", lambda e: self._read_clock())
        self.integrator_hint = tk.Label(self.clock_frame, text="", bg=theme.PANEL,
                                        fg=theme.TEXT_FAINT, font=self.fonts.small,
                                        wraplength=280, justify="left", anchor="w")
        self.integrator_hint.pack(fill="x", pady=(4, 12))

        # How hard the machine works, as opposed to what it is working on.
        # None of these changes the question - they change how long the answer
        # takes and how many digits of it are worth reading - which is why they
        # sit below the clock rather than in it, and why all of them may be left
        # empty. Empty is not zero here: it means the app's own default, and a
        # study that never touches these does not carry them.
        tk.Label(self.clock_frame, text="NUMERICAL ACCURACY", bg=theme.PANEL,
                 fg=theme.TEXT_MUTED, font=self.fonts.label,
                 anchor="w").pack(fill="x", pady=(0, 2))
        self.solver_vars = {}
        self._number_rows((("rtol", "Relative tolerance", "1e-6"),
                           ("atol", "Absolute tolerance", "1e-9"),
                           ("max_step", "Max internal step", "seconds; auto"),
                           ("jacobian_age", "Reuse Jacobian", "25"),
                           ("workers", "Runs at once", "all cores")))
        self.solver_hint = tk.Label(self.clock_frame, text="", bg=theme.PANEL,
                                    fg=theme.TEXT_FAINT, font=self.fonts.small,
                                    wraplength=280, justify="left", anchor="w")
        self.solver_hint.pack(fill="x", pady=(4, 12))

        # Coupling is its own concern and now reads as one. Nothing above
        # changes what the answer is, only how precisely it is computed;
        # everything below changes what a coupled answer means. Under one
        # heading the reader had to sort those two apart unaided.
        tk.Label(self.clock_frame, text="ENGINE COUPLING", bg=theme.PANEL,
                 fg=theme.TEXT_MUTED, font=self.fonts.label,
                 anchor="w").pack(fill="x", pady=(0, 2))
        # Two engines that each need the other's answer cannot be put in an
        # order. Off, that is refused outright; on, the macro step is repeated
        # until they agree. It is off by default because it multiplies the
        # cost of every engine in the loop by the number of sweeps, and that
        # is the user's money.
        self.coupling_var = tk.BooleanVar(
            value=self.study.schedule.get("coupling") == "picard")
        ttk.Checkbutton(self.clock_frame,
                        text="Solve engine feedback loops by iteration",
                        variable=self.coupling_var,
                        command=self._read_clock).pack(fill="x", pady=(6, 0))

        # The other half of the same idea. The tickbox above lets two engines
        # agree with each other; this one makes them agree with the state the
        # step actually reaches, instead of the one it started from.
        self.step_var = tk.BooleanVar(
            value=self.study.schedule.get("coupling_time") == "end")
        ttk.Checkbutton(self.clock_frame,
                        text="Close each step on itself (implicit in time)",
                        variable=self.step_var,
                        command=self._read_clock).pack(fill="x", pady=(2, 4))
        self._number_rows((("coupling_tol", "Agree to within", "1e-4"),
                           ("coupling_iters", "Sweeps allowed", "20"),
                           ("coupling_relax", "Damping", "1.0")))
        self.coupling_hint = tk.Label(self.clock_frame, text="", bg=theme.PANEL,
                                      fg=theme.TEXT_FAINT, font=self.fonts.small,
                                      wraplength=280, justify="left", anchor="w")
        self.coupling_hint.pack(fill="x", pady=(4, 14))

        tk.Label(self.clock_frame,
                 text="Runs it. Everything moves on one clock, so the chemistry "
                      "sees the temperature the heat model has at that instant "
                      "rather than the one it had at the top of the step. "
                      "Anything that could not be connected is listed on the "
                      "left before a single step is taken - nothing is quietly "
                      "left at zero.",
                 bg=theme.PANEL, fg=theme.TEXT_FAINT, font=self.fonts.small,
                 wraplength=280, justify="left", anchor="w").pack(fill="x",
                                                                  pady=(8, 0))
        self._write_contract()

    def _number_rows(self, rows):
        """One labelled entry per setting, all of them optional.

        Blank is not zero: it means the app's own default, and a study that
        never touched a setting does not carry it. The grey text beside each
        box is what happens when it is left alone.
        """
        for key, label, default in rows:
            row = tk.Frame(self.clock_frame, bg=theme.PANEL)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=label, bg=theme.PANEL, fg=theme.TEXT_MUTED,
                     font=self.fonts.small, width=18, anchor="w").pack(side="left")
            held = self.study.schedule.get(key)
            var = tk.StringVar(value="" if held is None else str(held))
            self.solver_vars[key] = var
            entry = ttk.Entry(row, textvariable=var, width=11, style="Data.TEntry")
            entry.pack(side="left")
            entry.bind("<FocusOut>", lambda e: self._read_clock())
            tk.Label(row, text=default, bg=theme.PANEL, fg=theme.TEXT_FAINT,
                     font=self.fonts.small).pack(side="left", padx=(6, 0))

    def _write_solver_hint(self):
        """
        What each setting under the clock actually costs.

        Every one of them is an honest trade rather than free speed, and the
        text says which trade: the Jacobian one is only true of ros2, and the
        worker count only matters for a question that makes several runs.
        Written into two paragraphs, one under each heading, because a reader
        looking up a single box should not have to read about seven others to
        find it.
        """
        if not getattr(self, "solver_hint", None):
            return
        schedule = self.study.schedule
        rtol = schedule.get("rtol")
        age = schedule.get("jacobian_age")
        parts = []
        if rtol is None:
            parts.append("Tolerance decides when a step is close enough. "
                         "Tighten it and the run costs more and answers the "
                         "same question; it is not a way to ask a better one.")
        else:
            parts.append(f"Relative tolerance {rtol:g}. Tightening it controls "
                         "local numerical error; it does not measure physical accuracy.")
        parts.append("Absolute tolerance controls small state values in their own "
                     "units. Max internal step limits continuous integration. "
                     "Known pulse edges are resolved automatically; custom formulas "
                     "may need a smaller step. Halve the macro step separately "
                     "to check external-engine coupling and sampled peaks.")
        if schedule.get("integrator") == "ros2":
            if age == 0:
                parts.append("The Jacobian is rebuilt every step. Compare this "
                             "with reuse when checking numerical convergence.")
            elif age is None:
                parts.append("The Jacobian is reused across steps and rebuilt "
                             "when it stops paying, which is most of why these "
                             "runs finish in seconds rather than minutes. Set "
                             "it to 0 to rebuild every step and confirm an "
                             "answer does not move.")
            else:
                parts.append(f"One Jacobian serves up to {age:d} accepted "
                             f"steps. Higher is faster and leans harder on the "
                             f"error estimate; 0 rebuilds every step.")
        else:
            parts.append("Reusing the Jacobian is a ros2 setting - rk45 and "
                         "rk4 never build one, so it does nothing here.")

        coupled = []
        if schedule.get("coupling") == "picard":
            coupled.append(
                f"Engine feedback loops are solved by repeating each macro "
                f"step until the exchanged values stop moving by more than "
                f"{schedule.get('coupling_tol', 1e-4):g} relative. Every engine "
                f"in a loop runs once per sweep, so this multiplies their cost. "
                f"Damping below 1 settles a loop that oscillates; a loop that "
                f"will not converge stops the run rather than reporting the "
                f"last guess. The residual is reported with the result.")
        else:
            coupled.append(
                "Two engines that each need the other's answer cannot be put "
                "in an order, and without iteration the run is refused rather "
                "than sequenced arbitrarily. Turn it on if a study has that "
                "shape - an engine's own heat changing the transport that "
                "produced it, for instance.")

        if schedule.get("coupling_time") == "end":
            coupled.append(
                "Each macro step is re-solved until the engines and the state "
                "the step reaches agree, so nothing is left describing a state "
                "the model has already left. It costs a sweep's worth of every "
                "engine, not only the ones in a loop.")
        else:
            coupled.append(
                "An engine is asked at the start of each macro step and its "
                "answer is held across it, which lags by one step. With strong "
                "feedback that lag is not just inaccurate, it is unstable - "
                "closing the step on itself fixes that, at the cost of "
                "re-solving the step.")

        many = self.study.study_type in ("map", "uncertainty", "bound",
                                         "sensitivity", "screen", "compare",
                                         "sobol")
        workers = schedule.get("workers")
        if not many:
            parts.append("Runs at once only matters for a question that makes "
                         "several runs; this one makes a single run.")
        elif workers is None:
            parts.append("The runs of this study do not depend on one another, "
                         "so they are spread across the machine's cores. Set it "
                         "to 1 to keep everything in one process - the answer "
                         "is the same either way, only slower.")
        elif int(workers) <= 1:
            parts.append("One run at a time. The answer is the same as on any "
                         "number of cores; this is simply the slow way.")
        else:
            parts.append(f"Up to {int(workers)} runs at once.")
        self.solver_hint.configure(text="  ".join(parts))
        if not self.study.engine_uses:
            # Nothing to couple. Said once, rather than describing at length a
            # setting that cannot apply to this study yet.
            coupled = ["This study has no external engines, so nothing here "
                       "applies to it yet. The settings stay put for when one "
                       "is added."]
        self.coupling_hint.configure(text="  ".join(coupled))

    def _read_clock(self):
        for key, var in self.clock_vars.items():
            try:
                self.study.schedule[key] = float(var.get())
            except ValueError:
                pass
        self.study.schedule["integrator"] = self.integrator_var.get()
        if getattr(self, "coupling_var", None) is not None:
            if self.coupling_var.get():
                self.study.schedule["coupling"] = "picard"
            else:
                # Explicit is the System's own default, so a study that never
                # asked for iteration should not carry a setting saying so.
                self.study.schedule.pop("coupling", None)
        if getattr(self, "step_var", None) is not None:
            if self.step_var.get():
                self.study.schedule["coupling_time"] = "end"
            else:
                self.study.schedule.pop("coupling_time", None)
        for key, var in getattr(self, "solver_vars", {}).items():
            text = var.get().strip()
            if not text:
                # Cleared means "whatever the solver thinks", which no number
                # typed here can stand for. Carrying the last value instead
                # would make a default the study never chose look chosen.
                self.study.schedule.pop(key, None)
                continue
            try:
                self.study.schedule[key] = (
                    int(float(text))
                    if key in ("jacobian_age", "workers", "coupling_iters")
                    else float(text))
            except ValueError:
                pass
        self._write_contract()

    def _write_contract(self):
        stiff = any(d.capability in ("chemistry", "defect_kinetics", "radiolysis")
                    for d in self.study.domains)
        if stiff and self.study.schedule.get("integrator") != "ros2":
            note = ("Chemistry or defect kinetics is on. Those run fast and "
                    "slow at once - recombination in nanoseconds beside "
                    "composition over hours - and rk45 will crawl through it. "
                    "ros2 is the one to use.")
        elif stiff:
            note = ("ros2, because chemistry and defect kinetics are stiff: "
                    "recombination in nanoseconds, composition over hours.")
        else:
            note = ("Nothing switched on runs fast and slow at once, so "
                    "rk45 is fine.")
        self.integrator_hint.configure(text=note)
        self._write_solver_hint()
        self.clock_canvas.itemconfigure(self._clock_window,
            state="normal" if self.study.needs_clock() else "hidden")
        text = self.contract
        text.configure(state="normal")
        text.delete("1.0", "end")

        def line(body, tag="dim"):
            text.insert("end", body + "\n", tag)

        def heading(body):
            text.insert("end", "\n" + body.upper() + "\n", "h")

        spec = self.study.type_spec()
        heading("What you asked")
        for goal in self.study.goals:
            line(f"  {goal.ask or goal.quantity}")
            line(f"      {goal.describe()}", "dim")
        if spec:
            line(f"  Asked as: {spec.label.lower()} - {spec.says.lower()}")

        conditions = self.study.conditions()
        if conditions:
            heading("What it is under")
            for line_text in conditions:
                line("  " + line_text)

        heading("What will run")
        rows = self.study.will_run()
        if not rows:
            line("  Nothing yet.", "warn")
        for row in rows:
            line(("  + " if row["ready"] else "  o ") + row["what"],
                 "ok" if row["ready"] else "warn")
            line(f"      in {row['where']}   -   because: {row['why']}", "dim")

        heading("What it will not tell you")
        for what, limit in self.study.wont_tell():
            line(f"  {what}")
            line(f"      {limit}", "dim")

        heading("What is missing")
        missing = self.study.missing()
        if not missing:
            line("  Nothing. Every quantity has an owner.", "ok")
        for item in missing:
            line(("  ! " if item["blocking"] else "  . ") + item["text"],
                 "bad" if item["blocking"] else "warn")
            if item["detail"]:
                line(f"      {item['detail']}", "dim")

        heading("Where the numbers came from")
        line("  Nobody was asked for these. Anything not marked measured is a "
             "rule or an average, and is worth replacing if the answer turns "
             "on it.", "dim")
        for region in self.view().filled():
            body = self.spec().regions.get(region.name)
            if body is None or not body.mixture:
                continue
            wanted = ["conductivity", "specific_heat"]
            if getattr(body, "damage", False):
                wanted.append("displacement_energy")
            # Looked up at the temperature the body starts at, since that is
            # the only one known before the run.
            values = body.mixture.provenance(wanted, body.temperature)
            weakest = max((v.tier for v in values),
                          key=lambda t: g4props.TIERS.index(t)
                          if t in g4props.TIERS else 99)
            tag = "ok" if weakest in ("stated", "measured", "derived",
                                      "mixed") else "warn"
            line(f"  {region.name}", tag)
            for value in values:
                line(f"      {value.name}: {value.describe()}", "dim")
            sigma = g4props.macroscopic(body.mixture, temperature=body.temperature)
            if sigma.value > 0:
                path = g4props.mean_free_path(body.mixture,
                                              temperature=body.temperature)
                line(f"      thermal absorption: {sigma.value:.4g} 1/m, "
                     f"mean free path {path.value * 1000:.4g} mm   "
                     f"[{sigma.tier}] summed over the isotopes present", "dim")
            packing = body.mixture.packing_fraction()
            if packing < 0.98 or packing > 1.02:
                line(f"      packed at {packing * 100:.0f}% of what its "
                     f"substances imply - everything that scales with how much "
                     f"matter is there scales with this", "warn")

        heading("What it costs")
        line("  " + self.study.cost_note())

        heading("Can it run?")
        plan = self.plan(rebuild=True)
        if plan.ready():
            line("  Yes. " + "; ".join(plan.describe()), "ok")
        else:
            # Two different answers wearing the same coat. A study that is
            # wired correctly needs an installation, not an edit, and saying
            # so is the difference between a five-minute fix and an afternoon.
            if plan.problems:
                line("  Not yet:", "bad")
                for problem in plan.problems:
                    line("    ! " + problem, "bad")
            if plan.unavailable:
                if plan.wired():
                    line("  The study is sound. This machine is missing what "
                         "it needs to run:", "warn")
                else:
                    line("  Also missing on this machine:", "warn")
                for missing in plan.unavailable:
                    line("    - " + missing, "warn")
                line("    See ENGINE_INTEGRATIONS.md for how each solver is "
                     "installed and reached.", "dim")
        for note in plan.notes:
            line("    . " + note, "warn")
        text.configure(state="disabled")
        self.run_button.state(["!disabled"] if plan.ready() else ["disabled"])

    def _run(self):
        plan = self.plan(rebuild=True)
        if not plan.ready():
            if plan.wired():
                messagebox.showerror(
                    "Not installed here",
                    "This study is wired correctly. This machine has not got "
                    "what it needs to run it:\n\n  "
                    + "\n  ".join(plan.unavailable)
                    + "\n\nENGINE_INTEGRATIONS.md says how each solver is "
                      "installed and reached.", parent=self.app)
            else:
                messagebox.showerror(
                    "Not ready to run", "This study cannot run yet:\n\n  "
                    + "\n  ".join(plan.problems + plan.unavailable),
                    parent=self.app)
            return
        said = [self._geant4_line() + "."] if self._uses_geant4() else []
        if self._empty_line():
            said.append(self._empty_line())          # piece 2, Gate's C6
        dialog = RunDialog(self.app, plan, said=said)
        self.app.wait_window(dialog)
        if dialog.result is not None:
            self.result = dialog.result
            self._result_time = dialog.result.t[-1] if dialog.result.t else 0.0
            self._panels.pop("results", None)
            self.current = "results"
            self._render()

    def _open_saved_run(self, folder=None):
        """
        A saved run, read back by g4runfile.load with the study open now, so
        that where the two differ is said both ways; the open study is not
        changed. What load refuses is shown in its own words and nothing
        opens. Returns the window, or None (stage 7b, M1d).
        """
        if folder is None:
            folder = filedialog.askdirectory(parent=self.app, title="Open a saved run",
                                             initialdir=g4runfile.runs_folder(),
                                             mustexist=True)
            if not folder:
                return None
        try:
            saved = g4runfile.load(folder, study=self.study, spec=self.spec())
        except (g4runfile.SavedRunError, OverflowError) as error:
            messagebox.showerror("Open a saved run", str(error), parent=self.app)
            return None
        return SavedRunDialog(self.app, saved)


    # ==================================================================
    # Watching it
    # ==================================================================
    def _build_results(self, parent):
        """
        The run, played back: the bodies in 3D and the traces on one clock.

        Two views of the same instant rather than two pictures of the same run -
        drag the time bar and the geometry moves, the tint follows the field,
        and the cursor slides along the traces together. A number in a table is
        a poor way to notice that a rod withdrew while the wrong thing was
        heating up.

        Three pages, because a run answers three different kinds of question
        and they do not fit on one screen:

            Playback     the bodies and the traces, on one clock
            Fields       what a single number per body cannot carry - where
                         inside it happened, and how much of it
            How it went  the run's account of itself: what it cost, and what
                         it left open at the boundaries

        The time bar is below all three and drives all three, so scrubbing
        moves the geometry, the traces and the field together. They are one
        instrument, not three pictures.
        """
        self.result_tabs = ttk.Notebook(parent)
        self.result_tabs.pack(fill="both", expand=True)

        playback = tk.Frame(self.result_tabs, bg=theme.PANEL)
        self.result_tabs.add(playback, text="  Playback  ")

        fields_page = tk.Frame(self.result_tabs, bg=theme.PANEL)
        self.result_tabs.add(fields_page, text="  Fields  ")
        self._build_field_page(fields_page)

        quality_page = tk.Frame(self.result_tabs, bg=theme.PANEL)
        self.result_tabs.add(quality_page, text="  How it went  ")
        self._build_quality_page(quality_page)

        split = tk.Frame(playback, bg=theme.PANEL)
        split.pack(fill="both", expand=True)

        left = tk.Frame(split, bg=theme.PANEL)
        left.pack(side="left", fill="both", expand=True)

        head = tk.Frame(left, bg=theme.PANEL)
        head.pack(fill="x")
        tk.Label(head, text="TINTED BY", bg=theme.PANEL, fg=theme.TEXT_MUTED,
                 font=self.fonts.label).pack(side="left")
        self.field_var = tk.StringVar()
        self.field_combo = ttk.Combobox(head, textvariable=self.field_var,
                                        state="readonly", width=26)
        self.field_combo.pack(side="left", padx=(8, 0))
        self.field_combo.bind("<<ComboboxSelected>>", lambda e: self._show_moment())
        self.view_var = tk.StringVar(value="3d")
        for label, value in (("2D", "2d"), ("3D", "3d")):
            ttk.Radiobutton(head, text=label, variable=self.view_var, value=value,
                            command=self._result_view_mode).pack(side="right",
                                                                 padx=4)

        self.result_preview = g4preview.GeometryPreview(left, self.fonts,
                                                        width=430, height=300)
        self.result_preview.pack(fill="both", expand=True, pady=(4, 0))
        self.result_preview.set_mode("3d")
        self.field_scale = tk.Label(left, text="", bg=theme.PANEL,
                                    fg=theme.TEXT_MUTED, font=self.fonts.small,
                                    anchor="w", justify="left", wraplength=430)
        self.field_scale.pack(fill="x", pady=(2, 0))

        right = tk.Frame(split, bg=theme.PANEL)
        right.pack(side="left", fill="both", expand=True, padx=(14, 0))

        picker = tk.Frame(right, bg=theme.PANEL)
        picker.pack(fill="x")
        tk.Label(picker, text="SHOWING", bg=theme.PANEL, fg=theme.TEXT_MUTED,
                 font=self.fonts.label).pack(side="left")
        self.normalise_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(picker, text="each on its own scale",
                        variable=self.normalise_var,
                        command=self._show_series).pack(side="right")
        self.log_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(picker, text="log", variable=self.log_var,
                        command=self._show_series).pack(side="right", padx=(0, 10))

        holder = tk.Frame(right, bg=theme.PANEL)
        holder.pack(fill="x")
        self.series_list = tk.Listbox(holder, selectmode="multiple", height=6,
                                      exportselection=False)
        theme.style_listbox(self.series_list)
        scroll = ttk.Scrollbar(holder, orient="vertical",
                               command=self.series_list.yview)
        self.series_list.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.series_list.pack(side="left", fill="both", expand=True)
        self.series_list.bind("<<ListboxSelect>>", lambda e: self._show_series())

        self.result_plot = g4sysui.TimeSeriesPlot(right, self.fonts, height=250)
        self.result_plot.pack(fill="both", expand=True, pady=(8, 0))

        bar = tk.Frame(parent, bg=theme.PANEL)
        bar.pack(fill="x", pady=(10, 0))
        self.play_button = ttk.Button(bar, text="Play", style="Accent.TButton",
                                      command=self._toggle_play)
        self.play_button.pack(side="left")
        self.result_time_label = tk.Label(bar, text="", bg=theme.PANEL,
                                          fg=theme.TEXT, font=self.fonts.data_sm,
                                          width=12, anchor="w")
        self.result_time_label.pack(side="left", padx=(10, 6))
        self.result_scale = ttk.Scale(bar, from_=0.0, to=1.0,
                                      orient="horizontal",
                                      command=self._scrub_result)
        self.result_scale.pack(side="left", fill="x", expand=True, padx=(0, 12))
        ttk.Button(bar, text="Save what is shown", style="Small.TButton",
                   command=lambda: self._export(False)).pack(side="right")
        ttk.Button(bar, text="Save everything", style="Small.TButton",
                   command=lambda: self._export(True)).pack(side="right",
                                                            padx=(0, 8))
        # The two that leave the app. A report is the run written down for
        # somebody without this app; the ParaView files are the fields handed
        # to the tool that already does three dimensions properly.
        ttk.Button(bar, text="For ParaView…", style="Small.TButton",
                   command=self._export_paraview).pack(side="right", padx=(0, 8))
        ttk.Button(bar, text="Report…", style="Small.TButton",
                   command=self._export_report).pack(side="right", padx=(0, 8))
        self._load_results()

    def _build_field_page(self, parent):
        """The fields: a profile through a body, or a mesh cut open.

        Which widgets appear is decided by what the run recorded, not by what
        the app can draw. A study with no field at all gets one sentence
        saying so and why, which is more use than three empty frames.
        """
        head = tk.Frame(parent, bg=theme.PANEL)
        head.pack(fill="x", pady=(2, 6))
        tk.Label(head, text="FIELD", bg=theme.PANEL, fg=theme.TEXT_MUTED,
                 font=self.fonts.label).pack(side="left")
        self.field_signal_var = tk.StringVar()
        self.field_signal_combo = ttk.Combobox(
            head, textvariable=self.field_signal_var, state="readonly",
            width=40)
        self.field_signal_combo.pack(side="left", padx=(8, 0))
        self.field_signal_combo.bind("<<ComboboxSelected>>",
                                     lambda e: self._show_field())
        # Only for a field with more than one number per place - a stress
        # tensor, a displacement vector. Hidden otherwise, because a choice
        # with one option is a question nobody needed asking.
        self.read_as_label = tk.Label(head, text="READ AS", bg=theme.PANEL,
                                      fg=theme.TEXT_MUTED, font=self.fonts.label)
        self.read_as_var = tk.StringVar()
        self.read_as_combo = ttk.Combobox(head, textvariable=self.read_as_var,
                                          state="readonly", width=14)
        self.read_as_combo.bind("<<ComboboxSelected>>",
                                lambda e: self._show_field())

        self.mesh_mode_var = tk.StringVar(value="surface")
        self.mesh_controls = tk.Frame(head, bg=theme.PANEL)
        self.mesh_controls.pack(side="right")
        for label, value in (("Surface", "surface"), ("Cut", "slice")):
            ttk.Radiobutton(self.mesh_controls, text=label,
                            variable=self.mesh_mode_var, value=value,
                            command=self._mesh_mode).pack(side="left", padx=3)
        self.cut_axis_var = tk.StringVar(value="z")
        for axis in ("x", "y", "z"):
            ttk.Radiobutton(self.mesh_controls, text=axis,
                            variable=self.cut_axis_var, value=axis,
                            command=self._mesh_cut).pack(side="left")
        self.cut_where = ttk.Scale(self.mesh_controls, from_=0.0, to=1.0,
                                   orient="horizontal", length=90)
        # Set before the command is attached: a ttk.Scale calls its command
        # when it is set, and at this point the view it would move has not
        # been built yet.
        self.cut_where.set(0.5)
        self.cut_where.configure(command=lambda v: self._mesh_cut())
        self.cut_where.pack(side="left", padx=(6, 0))

        body = tk.Frame(parent, bg=theme.PANEL)
        body.pack(fill="both", expand=True)
        self.field_empty = tk.Label(
            body, bg=theme.PANEL, fg=theme.TEXT_MUTED, font=(self.fonts.ui, 11),
            wraplength=560, justify="left",
            text="This run recorded no field.\n\nA field is what a solver "
                 "computes at places inside a body - a temperature at every "
                 "node of a mesh, or a profile down a pin. A study whose "
                 "bodies are all lumped has one number each instead, and "
                 "those are on the Playback page.")
        self.mesh_view = g4viewui.MeshView(body, self.fonts, width=430,
                                           height=340)
        self.profile_view = g4viewui.ProfileView(body, self.fonts, height=250)
        self.carpet_view = g4viewui.CarpetView(body, self.fonts, height=210)
        self.field_facts = tk.Label(parent, text="", bg=theme.PANEL,
                                    fg=theme.TEXT_MUTED, anchor="w",
                                    justify="left", font=self.fonts.data_sm)
        self.field_facts.pack(fill="x", pady=(4, 0))
        # Wrapped to whatever width the page has, since a sentence that runs
        # off the edge loses exactly the clause that explains the colours.
        self.field_facts.bind(
            "<Configure>",
            lambda e: self.field_facts.configure(wraplength=max(e.width - 8, 200)))
        self._field_body = body

    def _build_quality_page(self, parent):
        """How the run went - the panel, and the residual it left behind."""
        self.quality_view = g4viewui.QualityView(parent, self.fonts)
        self.quality_view.pack(fill="both", expand=True)

    # -- filling it in -------------------------------------------------------
    def _load_results(self):
        result = self.result
        if result is None:
            return
        names = sorted(n for n in result.data if not n.startswith("_"))
        self.series_list.delete(0, "end")
        for name in names:
            self.series_list.insert("end", name)
        # Pre-select what the study actually asked about, so the first thing on
        # screen is the answer rather than an empty plot.
        wanted = []
        for goal in self.study.goals:
            for region in (goal.where or [r.name for r in self.view().filled()]):
                found = g4studytypes.goal_signal(result, goal, region)
                if found in names:
                    wanted.append(found)
        for index, name in enumerate(names):
            if name in wanted:
                self.series_list.selection_set(index)
        if not wanted and names:
            self.series_list.selection_set(0)

        fields = self._tintable()
        self.field_combo.configure(values=["(nothing - just the bodies)"] + fields)
        self.field_var.set(fields[0] if fields else "(nothing - just the bodies)")

        choices = self._field_signals()
        self.field_signal_combo.configure(values=[shown for shown, _n in choices])
        if choices:
            self.field_signal_var.set(choices[0][0])
        else:
            self.field_signal_var.set("")
        self.quality_view.show(result)

        span = result.t[-1] if result.t else 1.0
        self.result_scale.configure(to=max(span, 1e-9))
        self.result_scale.set(span)
        self._show_series()
        self._show_moment(span)
        self._show_field()

    def _tintable(self):
        """Quantities that exist for more than one body, so a tint means something."""
        result = self.result
        if result is None:
            return []
        counts = {}
        for name in result.data:
            quantity, region = _quantity_of(name)
            if quantity and region:
                counts.setdefault(quantity, set()).add(region)
        return sorted(q for q, regions in counts.items() if regions)

    def _show_series(self):
        if self.result is None:
            return
        names = [self.series_list.get(i) for i in self.series_list.curselection()]
        self.result_plot.show(self.result, names,
                              log_y=self.log_var.get(),
                              normalise=self.normalise_var.get())
        self.result_plot.set_marker(self._result_time)

    def _scrub_result(self, value):
        self._result_time = float(value)
        self._show_moment(self._result_time)

    def _show_moment(self, moment=None):
        """Put both views at one instant."""
        result = self.result
        if result is None:
            return
        if moment is None:
            moment = self._result_time
        self._result_time = float(moment)
        self.result_time_label.configure(text=g4sysui._time_text(self._result_time))
        self.result_plot.set_marker(self._result_time)

        import copy
        # config_at is given the result, so a body whose motion is driven by
        # something the model computed goes where it actually went.
        config = copy.deepcopy(self.spec().config_at(self._result_time, result))
        quantity = self.field_var.get()
        values = {}
        if quantity and not quantity.startswith("("):
            for region in self.view().filled():
                name = g4studytypes.series_for(result, quantity, region.name)
                if name is None:
                    continue
                try:
                    values[region.name] = result.at(name, self._result_time)
                except Exception:
                    pass
        # Tinted and ghosted body by body as placed - each of a repeat's bodies
        # by its own value, and ghosted only where it holds no matter itself -
        # through the preview's colours by a placed body's name: a colour is
        # written on what somebody wrote, and a repeat's bodies are written
        # nowhere (review 9, D4; this read the written names, and every tube
        # of the bank was drawn ghosted).
        try:
            placed = [volume["name"] for volume in g4placement.volumes(config)]
        except g4placement.PlacementError:
            placed = []         # the preview says why, where it would draw
        colours = {}
        if values:
            finite = [v for v in values.values() if v == v]
            low, high = (min(finite), max(finite)) if finite else (0.0, 1.0)
            span = (high - low) or 1.0
            for name in placed:
                value = values.get(name)
                colours[name] = ("0.30 0.34 0.40 0.18" if value is None
                                 else g4sysui.ramp_colour((value - low) / span))
            unit = g4catalog.quantity(quantity)
            self.field_scale.configure(
                text=f"{quantity}: {low:.4g} to {high:.4g} "
                     f"{unit.unit if unit else ''}   (blue is low, red is high)")
        else:
            for name in placed:
                region = self.spec().regions.get(name)
                if region is None or not region.mixture:
                    colours[name] = "0.30 0.34 0.40 0.18"
            self.field_scale.configure(text="")
        self.result_preview.show(config, colours)
        self._move_fields()

    def _move_fields(self):
        """Put the field views at the instant everything else is showing.

        Cheaper than rebuilding the page: the widgets and the colour range
        stay as they are and only the values move, which is what makes
        dragging the time bar over a meshed body feel like one instrument
        rather than a slide show.
        """
        if not hasattr(self, "mesh_view"):
            return
        name, series = self._chosen_field()
        series, read_as = self._drawable(name, series)
        if not series:
            return
        field = min(series, key=lambda pair: abs(pair[0] - self._result_time))[1]
        if hasattr(field, "mesh"):
            _block, quantity, _rank, _body = g4viz.read_signal(name)
            self.mesh_view.show(field, quantity=(f"{quantity}, {read_as}"
                                                 if read_as else quantity),
                                unit=self._unit_of(quantity),
                                span=g4viz.value_span(series))
        else:
            self.profile_view.set_moment(self._result_time)
            self.carpet_view.set_marker(self._result_time)

    def _result_view_mode(self):
        self.result_preview.set_mode(self.view_var.get())
        self._show_moment()

    # -- the fields page -----------------------------------------------------
    def _field_signals(self):
        """The recorded fields, each once, labelled the way a person reads.

        A quantity published at two ranks is one field under two signal names,
        and offering both in the list invites the reader to hunt for a
        difference that is not there. Returns [(what to show, signal name)].
        """
        result = self.result
        if result is None or not result.fields:
            return []
        seen, choices = set(), []
        for name in result.field_names():
            series = result.field_series(name)
            if not series:
                continue
            key = g4viz.identity(series[-1][1])
            if key in seen:
                continue
            seen.add(key)
            _block, quantity, rank, body = g4viz.read_signal(name)
            shape = ("on a mesh" if hasattr(series[-1][1], "mesh")
                     else "along one direction")
            where = f" in {body}" if body else ""
            choices.append((f"{quantity}{where}  ·  {shape}", name))
        return choices

    def _chosen_field(self):
        """(signal name, its whole series) for whatever the combo box says."""
        label = self.field_signal_var.get()
        for shown, name in self._field_signals():
            if shown == label:
                return name, self.result.field_series(name)
        return None, []

    def _drawable(self, name, series):
        """The series as one number per place, and what that number is.

        A field with several numbers per place - six for a stress tensor - is
        read as the scalar chosen under READ AS, and every view downstream is
        handed that. Drawn raw it would put the tensor's list at the mesh's
        points one entry each: the wrong numbers, in a convincing picture.
        """
        if not series or getattr(series[-1][1], "components", 1) == 1:
            return series, ""
        _block, quantity, _rank, _body = g4viz.read_signal(name)
        views = g4viz.scalar_views(series[-1][1], quantity)
        how = self.read_as_var.get()
        if how not in views:
            how = views[0]
            self.read_as_var.set(how)
        return ([(t, g4viz.as_scalar(f, how, quantity)[0]) for t, f in series],
                how)

    def _show_field(self):
        """Put the right widgets on the page for the field that was chosen."""
        for widget in (self.field_empty, self.mesh_view, self.profile_view,
                       self.carpet_view):
            widget.pack_forget()
        self.mesh_controls.pack_forget()
        self.read_as_label.pack_forget()
        self.read_as_combo.pack_forget()
        name, series = self._chosen_field()
        if series and getattr(series[-1][1], "components", 1) != 1:
            _block, quantity, _rank, _body = g4viz.read_signal(name)
            self.read_as_combo.configure(
                values=g4viz.scalar_views(series[-1][1], quantity))
            self.read_as_label.pack(side="left", padx=(14, 0))
            self.read_as_combo.pack(side="left", padx=(8, 0))
        series, read_as = self._drawable(name, series)
        if not series:
            self.field_empty.pack(fill="both", expand=True, padx=20, pady=20)
            self.field_facts.configure(text="")
            return

        _block, quantity, _rank, _body = g4viz.read_signal(name)
        unit = self._unit_of(quantity)
        low, high = g4viz.value_span(series)
        field = min(series, key=lambda pair: abs(pair[0] - self._result_time))[1]

        if hasattr(field, "mesh"):
            self.mesh_controls.pack(side="right")
            self.mesh_view.pack(fill="both", expand=True)
            self.mesh_view.show(field, quantity=(f"{quantity}, {read_as}"
                                                 if read_as else quantity),
                                unit=unit, span=(low, high))
            self.mesh_view.set_mode(self.mesh_mode_var.get())
            mesh = field.mesh
            self.field_facts.configure(
                text=f"{len(mesh.cells):,} {mesh.cell_type} cells over "
                     f"{len(mesh.points):,} points, in the {mesh.frame} frame. "
                     f"Over the whole run this field ran {g4viz.fmt(low)} to "
                     f"{g4viz.fmt(high)} {unit}, and the colours are held to "
                     f"that range so scrubbing time moves the field and not "
                     f"the scale under it.")
        else:
            self.profile_view.pack(fill="both", expand=True)
            self.carpet_view.pack(fill="both", expand=True, pady=(6, 0))
            self.profile_view.show(series, moment=self._result_time,
                                   quantity=quantity, unit=unit)
            self.carpet_view.show(series, quantity=quantity, unit=unit)
            self.carpet_view.set_marker(self._result_time)
            self.field_facts.configure(
                text=f"{len(field.values)} cells along "
                     f"{field.axis or 'one direction'} of the body, each a "
                     f"{'total in that cell' if field.kind == 'total' else 'value there'}"
                     f". Over the whole run, {g4viz.fmt(low)} to "
                     f"{g4viz.fmt(high)} {unit}.")

    def _unit_of(self, quantity):
        spec = g4catalog.quantity(quantity)
        return spec.unit if spec and spec.unit else ""

    def _mesh_mode(self):
        self.mesh_view.set_mode(self.mesh_mode_var.get())

    def _mesh_cut(self):
        self.mesh_view.set_cut(axis="xyz".index(self.cut_axis_var.get()),
                               fraction=float(self.cut_where.get()))
        if self.mesh_mode_var.get() != "slice":
            self.mesh_mode_var.set("slice")
            self.mesh_view.set_mode("slice")

    # -- playback ------------------------------------------------------------
    def _toggle_play(self):
        self._playing = not getattr(self, "_playing", False)
        self.play_button.configure(text="Pause" if self._playing else "Play")
        if self._playing:
            self._step_play()

    def _step_play(self):
        if not getattr(self, "_playing", False) or self.result is None:
            return
        span = self.result.t[-1] if self.result.t else 1.0
        moment = self._result_time + span / 200.0
        if moment > span:
            moment = 0.0
        self.result_scale.set(moment)         # drives _scrub_result
        self.app.after(50, self._step_play)

    # -- files ---------------------------------------------------------------
    def _export(self, everything):
        if self.result is None:
            return
        names = None if everything else [
            self.series_list.get(i) for i in self.series_list.curselection()]
        if names is not None and not names:
            messagebox.showinfo("Save", "Nothing is selected to save.",
                                parent=self.app)
            return
        path = filedialog.asksaveasfilename(
            title="Save results", defaultextension=".csv",
            initialfile=(self.study.title.replace(" ", "_") + ".csv"),
            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            self.result.write_csv(path, names)
        except Exception as e:
            messagebox.showerror("Save", str(e), parent=self.app)
            return
        messagebox.showinfo("Save", f"{len(names) if names else len(self.result.data)}"
                                    f" signals written to {os.path.basename(path)}.",
                            parent=self.app)

    def _export_report(self):
        """The whole run as one HTML file, figures and all."""
        if self.result is None:
            return
        path = filedialog.asksaveasfilename(
            title="Save a report of this run", defaultextension=".html",
            initialfile=(self.study.title.replace(" ", "_") + ".html"),
            filetypes=[("Web page", "*.html")])
        if not path:
            return
        try:
            import g4report
            g4report.write(path, self.result, study=self.study,
                           title=self.study.title)
        except Exception as e:
            messagebox.showerror("Save a report", str(e), parent=self.app)
            return
        messagebox.showinfo(
            "Save a report",
            f"Written to {os.path.basename(path)}.\n\nThe figures are inside "
            f"the file; there is nothing else to keep with it.",
            parent=self.app)

    def _export_paraview(self):
        """Every field as VTK, which ParaView opens as a playable time series."""
        if self.result is None:
            return
        if not self.result.fields:
            messagebox.showinfo(
                "For ParaView",
                "This run recorded no field, so there is nothing with a shape "
                "to export. The signals go out as CSV with “Save "
                "everything”.", parent=self.app)
            return
        directory = filedialog.askdirectory(
            title="A folder for the VTK files")
        if not directory:
            return
        try:
            import g4vtk
            written = g4vtk.write_result(directory, self.result)
        except Exception as e:
            messagebox.showerror("For ParaView", str(e), parent=self.app)
            return
        collections = [os.path.basename(p) for p in written
                       if p.endswith(".pvd")]
        if collections:
            how = ("Open the .pvd and the run is a time series with a working "
                   "play button: " + ", ".join(collections))
        else:
            how = ("Every field here is a profile - cells along one direction "
                   "of a body, with no place in space to put them - so they "
                   "are written as CSV rather than as a mesh.")
        messagebox.showinfo("For ParaView",
                            f"{len(written)} files written.\n\n{how}",
                            parent=self.app)

    # ==================================================================
    # Files
    # ==================================================================
    def _autofill(self):
        """
        Let a model on this machine answer the interview from a paragraph.

        Imported here rather than at the top: nothing else in the app needs a
        language model, and a machine with none should not pay an import for it
        - nor fail to open the System workspace if the module is missing.
        """
        try:
            import g4llmui
        except ImportError as e:
            messagebox.showerror(
                "Describe it in words",
                f"That part of the app is not installed: {e}", parent=self.app)
            return

        dialog = g4llmui.AutofillDialog(self.app, self.spec(), self.study)
        self.app.wait_window(dialog)
        if not getattr(dialog, "applied", False):
            return

        # The proposal is one transaction, so both the study and the staged
        # model may have moved.  Rebind the app's shared config dictionary and
        # refresh the spatial workspace before rebuilding derived study state.
        model = self.spec()
        if model.config is not self.app.config_data:
            self.app.config_data.clear()
            self.app.config_data.update(model.config)
            model.config = self.app.config_data
        model.sync_regions()
        self.spatial.on_geometry_changed()
        self._plan = None
        self.result = None
        self._resolved = False
        # The title entry belongs to a panel that may be gone, and it would
        # write the old title back over the new one the next time it was read.
        if getattr(self, "title_var", None) is not None:
            try:
                self.title_var.set(self.study.title)
            except tk.TclError:
                pass

        model_draft = getattr(getattr(dialog, "draft", None), "model", None)
        model_changes = len(model_draft.operations) if model_draft else 0
        message = ("Applied the reviewed description"
                   + (f" and {model_changes} model change(s)"
                      if model_changes else "")
                   + ".")
        self.app._log_write(message, "ok")
        # Straight to the review: the point of describing it in words is not
        # having to walk the steps, and everything behind this one is answered.
        self.current = "review" if self.study.goals else "goals"
        self._render()

    def _open_study(self):
        path = filedialog.askopenfilename(
            title="Open study", filetypes=[("Study", "*.json"), ("All", "*.*")])
        if not path:
            return
        try:
            study = g4study.Study.load(path)
            model = study.spec()
        except Exception as e:
            messagebox.showerror("Open study", str(e), parent=self.app)
            return

        # A study names bodies, so it is no use without them. Where the file
        # carries its own model, that comes too - the geometry, what fills it,
        # the reaction set and any motions - into this window's one geometry,
        # which the geometry panel edits and the Geant4 engine is handed.
        if model is not None:
            self.spatial.spec = model
            self.spatial.path = None
            self.app.config_data.clear()
            self.app.config_data.update(model.config)
            model.config = self.app.config_data
            self.app._log_write(
                "Opened %s, with the system it is about."
                % os.path.basename(path), "ok")
        else:
            self.app._log_write(
                "Opened %s. It carries no model, so the geometry already "
                "loaded is what it will run against."
                % os.path.basename(path))
        # The window's status counts what this changed; a test's bare window has none.
        if hasattr(self.app, "_refresh_status"):
            self.app._refresh_status()

        # Opening a saved study is a request to run its recorded physics, and
        # reading the file is what keeps it (`g4study.Domain.stated`): the
        # rule is the study's, so a script that loads a file and the app that
        # opens it hold the same study. Nothing is marked here.
        self.study = study
        self._plan = None
        self.result = None
        self._playing = False
        recorded = bool(study.domains or study.engine_uses)
        self._resolved = recorded
        for panel in self._panels.values():
            panel.destroy()
        self._panels.clear()
        if getattr(self, "title_var", None) is not None:
            self.title_var.set(study.title)
        self.current = "review" if recorded else "study_type"
        self._render()

    def _save_study(self):
        self._read_title()
        path = filedialog.asksaveasfilename(
            title="Save study", defaultextension=".json",
            initialfile=(self.study.title.replace(" ", "_") + ".json"),
            filetypes=[("Study", "*.json")])
        if not path:
            return
        try:
            # The system goes in the file too, so what is saved is openable on
            # its own rather than half of a pair.
            self.study.save(path, self.spec())
        except Exception as e:
            messagebox.showerror("Save study", str(e), parent=self.app)
            return
        messagebox.showinfo(
            "Save study",
            "Written to %s, with the system it is about." % os.path.basename(path),
            parent=self.app)


# ---------------------------------------------------------------------------
# Dialogs
#
# A dialog is used where a step needs a small structured record - a goal, a
# method choice - rather than one answer. Everything the flow can ask on the
# card itself, it does.
# ---------------------------------------------------------------------------

def _combo_values(pairs):
    labels = [label for _id, label in pairs]
    return labels, {label: key for key, label in pairs}


def goal_quantities():
    """Quantities a goal can sensibly point at, not the internal properties."""
    return [(name, spec) for name, spec in g4catalog.QUANTITIES.items()
            if spec.kind in ("state", "derived", "source")]


class GoalDialog(tk.Toplevel):
    """One thing the user wants to know, and what would count as bad - by the
    catalogue's criterion, the body's material's limit, or a limit of your own
    (stage 7b, M1d), with the account of which judges it."""

    SENSES = {"(none)": None, "not above": "not_above", "not below": "not_below"}

    def __init__(self, parent, view, goal=None, spec=None):
        super().__init__(parent)
        self.title("Edit goal" if goal else "What do you want to know?")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.view = view
        self.spec = spec
        self.result = None
        self.grab_set()

        self.ask_var = tk.StringVar(value=goal.ask if goal else "")
        ttk.Label(self, text="In your own words").grid(row=0, column=0, sticky="e",
                                                       padx=8, pady=(10, 4))
        ttk.Entry(self, textvariable=self.ask_var, width=46).grid(
            row=0, column=1, sticky="w", padx=8, pady=(10, 4))

        self._q_map = {}
        labels = []
        for name, spec in sorted(goal_quantities(), key=lambda kv: kv[0]):
            unit = f" [{spec.unit}]" if spec.unit else ""
            label = f"{name}{unit} - {spec.help}"
            labels.append(label)
            self._q_map[label] = name
        self.quantity_var = tk.StringVar()
        ttk.Label(self, text="Which quantity").grid(row=1, column=0, sticky="e",
                                                    padx=8, pady=4)
        combo = ttk.Combobox(self, textvariable=self.quantity_var, values=labels,
                             state="readonly", width=44)
        combo.grid(row=1, column=1, sticky="w", padx=8, pady=4)
        combo.bind("<<ComboboxSelected>>", lambda e: self._quantity_changed())

        ttk.Label(self, text="Where").grid(row=2, column=0, sticky="ne", padx=8,
                                           pady=4)
        holder = ttk.Frame(self)
        holder.grid(row=2, column=1, sticky="w", padx=8, pady=4)
        self.where_list = tk.Listbox(holder, selectmode="multiple", height=5,
                                     exportselection=False, width=44)
        theme.style_listbox(self.where_list)
        self.where_list.pack()
        for region in view.regions:
            self.where_list.insert("end", f"{region.name}  ({region.summary()})")
        ttk.Label(self, text="Select nothing to mean 'anywhere it applies'",
                  style="Muted.TLabel").grid(row=3, column=1, sticky="w", padx=8)

        ttk.Label(self, text="Counts as bad when").grid(row=4, column=0,
                                                        sticky="e", padx=8, pady=4)
        self.against_var = tk.StringVar()
        self.against_combo = ttk.Combobox(self, textvariable=self.against_var,
                                          state="readonly", width=44)
        self.against_combo.grid(row=4, column=1, sticky="w", padx=8, pady=4)
        self.against_hint = ttk.Label(self, text="", style="Muted.TLabel",
                                      wraplength=380, justify="left")
        self.against_hint.grid(row=5, column=1, sticky="w", padx=8)

        # Your limit (stage 7b, M1d; C3): it judges the goal where stated, in
        # the quantity's catalogue unit, and the account says what else is
        # shown beside it. What is not a limit is said in g4study's words.
        ttk.Label(self, text="Your limit").grid(row=6, column=0, sticky="e",
                                                padx=8, pady=4)
        limit_row = ttk.Frame(self)
        limit_row.grid(row=6, column=1, sticky="w", padx=8, pady=4)
        stated = getattr(goal, "limit", None) or {}
        sense = next((label for label, value in self.SENSES.items()
                      if value is not None and value == stated.get("sense")), "(none)")
        self.sense_var = tk.StringVar(value=sense)
        self.sense_combo = ttk.Combobox(limit_row, textvariable=self.sense_var,
                                        values=list(self.SENSES), state="readonly",
                                        width=12)
        self.sense_combo.pack(side="left")
        self.limit_var = tk.StringVar(value=self._number_text(stated.get("value")))
        ttk.Entry(limit_row, textvariable=self.limit_var, width=14,
                  style="Data.TEntry").pack(side="left", padx=(6, 0))
        self.unit_label = ttk.Label(limit_row, text="", style="Muted.TLabel")
        self.unit_label.pack(side="left", padx=(6, 0))
        self.account = ttk.Label(self, text="", style="Muted.TLabel",
                                 wraplength=380, justify="left")
        self.account.grid(row=7, column=1, sticky="w", padx=8)
        self.limit_message = ttk.Label(self, text="", style="Muted.TLabel",
                                       foreground=theme.DANGER, wraplength=380,
                                       justify="left")
        self.limit_message.grid(row=8, column=1, sticky="w", padx=8)

        ttk.Label(self, text="At time (s)").grid(row=9, column=0, sticky="e",
                                                 padx=8, pady=4)
        self.at_var = tk.StringVar(value="" if not goal or goal.at is None
                                   else str(goal.at))
        ttk.Entry(self, textvariable=self.at_var, width=16,
                  style="Data.TEntry").grid(row=9, column=1, sticky="w", padx=8)
        ttk.Label(self, text="Blank means 'at any point during the run'",
                  style="Muted.TLabel").grid(row=10, column=1, sticky="w", padx=8)

        # Which number of a field the goal is. A solver that hands back a
        # field holds more than one answer to "the stress in this part", and
        # the study says which - it is saved with the goal, where it can be
        # read, rather than chosen inside a bridge.
        ttk.Label(self, text="Which number").grid(row=11, column=0, sticky="e",
                                                  padx=8, pady=4)
        self.reduce_var = tk.StringVar(value=goal.reduce if goal else "")
        ttk.Combobox(self, textvariable=self.reduce_var, width=44,
                     values=["", "max", "min", "volume_mean",
                             "surface_mean(face)", "probe(x, y, z)", "sum"]).grid(
            row=11, column=1, sticky="w", padx=8, pady=4)
        ttk.Label(self, text="Blank means the body's own number: a total's sum, "
                             "a value's mean. A field also has its largest "
                             "value, its mean over a face, and its value at a "
                             "place, in metres.",
                  style="Muted.TLabel", wraplength=380, justify="left").grid(
            row=12, column=1, sticky="w", padx=8)

        buttons = ttk.Frame(self)
        buttons.grid(row=13, column=0, columnspan=2, pady=12)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left",
                                                                     padx=6)
        ttk.Button(buttons, text="Save", style="Accent.TButton",
                   command=self._save).pack(side="left", padx=6)

        if goal:
            for label, name in self._q_map.items():
                if name == goal.quantity:
                    self.quantity_var.set(label)
            for index, region in enumerate(view.regions):
                if region.name in goal.where:
                    self.where_list.selection_set(index)
        self._quantity_changed(goal.against if goal else "")
        # Every field the account reads, followed from here on.
        for var in (self.sense_var, self.limit_var, self.reduce_var, self.at_var,
                    self.ask_var):
            var.trace_add("write", lambda *a: self._limit_changed())
        self.where_list.bind("<<ListboxSelect>>", lambda e: self._limit_changed())
        self._limit_changed()

    @staticmethod
    def _number_text(value):
        """A stated number as it reads back exactly: 250.0 as 250, 0.1 as 0.1."""
        if value is None:
            return ""
        text = repr(value) if isinstance(value, float) else str(value)
        return text[:-2] if text.endswith(".0") else text

    def _limit_entered(self):
        """The limit as typed - None where nothing is - handed over as it is,
        so that what is not a limit is refused in g4study's words."""
        sense = self.SENSES.get(self.sense_var.get())
        text = self.limit_var.get().strip()
        if sense is None and not text:
            return None
        limit = {}
        if sense is not None:
            limit["sense"] = sense
        if text:
            try:
                limit["value"] = float(text)
            except ValueError:
                limit["value"] = text
        return limit

    def _draft(self):
        """The goal as the dialog holds it now, for the account and the check."""
        try:
            at = float(self.at_var.get()) if self.at_var.get().strip() else None
        except ValueError:
            at = None
        return g4study.Goal(
            ask=self.ask_var.get().strip(),
            quantity=self._q_map.get(self.quantity_var.get(), ""),
            where=[self.view.regions[i].name for i in self.where_list.curselection()],
            at=at, against=self._c_map.get(self.against_var.get(), ""),
            reduce=self.reduce_var.get().strip(), limit=self._limit_entered())

    def _account(self, draft):
        """Which limit judges the goal and what is shown beside it, as
        g4study.goal_limit says it - the material's limit followed as the
        compile follows it, on the draft alone, never the open study's goals."""
        if self.spec is not None:
            from types import SimpleNamespace
            g4compile.follow_material_limits(SimpleNamespace(goals=[draft]), self.spec)
        limit = g4study.goal_limit(draft)
        if limit.said:
            return limit.said
        if limit.judged is None:
            return "nothing judges it - it reports a number"
        return (g4study.limit_said(limit.source, limit.judged, limit.shown)
                or f"judged by {g4study.SOURCE_WORDS[limit.source]}: "
                   f"{limit.judged.describe()}")

    def _limit_changed(self):
        name = self._q_map.get(self.quantity_var.get(), "")
        entry = g4catalog.quantity(name) if name else None
        self.unit_label.configure(text=entry.unit if entry is not None else "")
        draft = self._draft()
        self.limit_message.configure(text="\n".join(g4study.limit_problems(draft)))
        self.account.configure(text=self._account(draft))

    def _quantity_changed(self, preselect=""):
        name = self._q_map.get(self.quantity_var.get(), "")
        self._c_map = {"(just report the number)": ""}
        for crit in g4catalog.criteria_for(name):
            self._c_map[f"{crit.label} - {crit.describe()}"] = crit.id
        self.against_combo.configure(values=list(self._c_map))
        chosen = ""
        for label, cid in self._c_map.items():
            if cid == preselect:
                chosen = label
        self.against_var.set(chosen or "(just report the number)")
        self._against_hint()
        self.against_combo.bind("<<ComboboxSelected>>",
                                lambda e: self._against_hint())

    def _against_hint(self):
        """The criterion picked, as the catalogue describes it; which limit
        then judges the goal is the account's (`_limit_changed`, through
        g4study.goal_limit - M1c left this dropdown to M1d)."""
        crit = g4catalog.criterion(self._c_map.get(self.against_var.get(), ""))
        if crit is None:
            self.against_hint.configure(
                text="A goal with a limit becomes pass/fail with a margin.")
        else:
            bits = [f"Applies to: {crit.applies_to}." if crit.applies_to else "",
                    f"Source: {crit.source}." if crit.source else "",
                    f"Stops applying: {crit.validity}." if crit.validity else ""]
            self.against_hint.configure(text=" ".join(b for b in bits if b))
        self._limit_changed()

    def _save(self):
        name = self._q_map.get(self.quantity_var.get(), "")
        if not name:
            messagebox.showerror(
                "What do you want to know?",
                "Choose which quantity this is about from the list. Your own "
                "words go in the top box; the quantity is what the model "
                "actually reports.", parent=self)
            return
        at = None
        if self.at_var.get().strip():
            try:
                at = float(self.at_var.get())
            except ValueError:
                messagebox.showerror(
                    "What do you want to know?",
                    "The time is not a number. Give it in seconds, or leave it "
                    "blank to mean at any point during the run.", parent=self)
                return
        reduce = self.reduce_var.get().strip()
        if reduce:
            import g4reduce
            try:
                g4reduce.parse(reduce)
            except g4reduce.ReductionError as error:
                messagebox.showerror("Which number?", str(error), parent=self)
                return
        goal = g4study.Goal(
            ask=self.ask_var.get().strip(), quantity=name,
            where=[self.view.regions[i].name
                   for i in self.where_list.curselection()],
            at=at, against=self._c_map.get(self.against_var.get(), ""),
            reduce=reduce, limit=self._limit_entered())
        problems = g4study.limit_problems(goal)
        if problems:
            messagebox.showerror("Your limit", "\n".join(problems), parent=self)
            return
        self.result = goal
        self.destroy()


class HaveDialog(tk.Toplevel):
    """Something the user already has. Asked early, on purpose."""

    def __init__(self, parent, view):
        super().__init__(parent)
        self.title("What do you already have?")
        self.resizable(False, False)
        theme.style_dialog(self)
        self.result = None
        self.grab_set()

        self.kind_var = tk.StringVar()
        labels, self._kind_map = _combo_values(g4study.Have.KINDS)
        ttk.Label(self, text="Kind").grid(row=0, column=0, sticky="e", padx=8,
                                          pady=(10, 4))
        ttk.Combobox(self, textvariable=self.kind_var, values=labels,
                     state="readonly", width=44).grid(row=0, column=1, sticky="w",
                                                      padx=8, pady=(10, 4))
        self.kind_var.set(labels[0])

        self.quantity_var = tk.StringVar()
        ttk.Label(self, text="Of what").grid(row=1, column=0, sticky="e", padx=8,
                                             pady=4)
        ttk.Combobox(self, textvariable=self.quantity_var,
                     values=[""] + sorted(g4catalog.QUANTITIES), state="readonly",
                     width=44).grid(row=1, column=1, sticky="w", padx=8, pady=4)

        self.where_var = tk.StringVar()
        ttk.Label(self, text="Where").grid(row=2, column=0, sticky="e", padx=8,
                                           pady=4)
        ttk.Combobox(self, textvariable=self.where_var, values=[""] + view.names(),
                     state="readonly", width=44).grid(row=2, column=1, sticky="w",
                                                      padx=8, pady=4)

        self.path_var = tk.StringVar()
        ttk.Label(self, text="File").grid(row=3, column=0, sticky="e", padx=8,
                                          pady=4)
        row = ttk.Frame(self)
        row.grid(row=3, column=1, sticky="w", padx=8, pady=4)
        ttk.Entry(row, textvariable=self.path_var, width=36).pack(side="left")
        ttk.Button(row, text="...", width=3, command=self._browse).pack(
            side="left", padx=(6, 0))

        self.note_var = tk.StringVar()
        ttk.Label(self, text="Note").grid(row=4, column=0, sticky="e", padx=8,
                                          pady=4)
        ttk.Entry(self, textvariable=self.note_var, width=46).grid(
            row=4, column=1, sticky="w", padx=8, pady=4)

        buttons = ttk.Frame(self)
        buttons.grid(row=5, column=0, columnspan=2, pady=12)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left",
                                                                     padx=6)
        ttk.Button(buttons, text="Add", style="Accent.TButton",
                   command=self._save).pack(side="left", padx=6)

    def _browse(self):
        path = filedialog.askopenfilename(parent=self, title="Pick the file")
        if path:
            self.path_var.set(path)

    def _save(self):
        self.result = g4study.Have(
            kind=self._kind_map.get(self.kind_var.get(), "measurement"),
            quantity=self.quantity_var.get(), where=self.where_var.get(),
            path=self.path_var.get().strip(), note=self.note_var.get().strip())
        self.destroy()


class ParamEditor(ttk.Frame):
    """
    The settings on one method, as fields.

    A method's constants are the numbers that decide its answer - an
    activation energy, a geometry factor, a heat of reaction - and until this
    existed the app could reach every capability and set none of them. A user
    could ask for creep and not say which alloy.

    Each `Param` knows its own kind, unit, range and what it is for, so the
    fields are generated rather than written out: adding a knob to the catalog
    puts it on the screen without touching this class. The help text is shown
    under the field rather than in a tooltip, because most of these are numbers
    nobody can sanity-check by looking at them.
    """

    MULTILINE = {"nuclides", "initial", "chain", "points"}

    def __init__(self, parent, params, values, fonts, on_change=None):
        super().__init__(parent)
        self.params = list(params)
        self.fonts = fonts
        self.on_change = on_change
        self.widgets = {}
        self.error = None

        if not self.params:
            ttk.Label(self, text="Nothing to set - this one has no settings "
                                 "of its own.",
                      style="Muted.TLabel").pack(anchor="w", pady=4)
            return

        canvas = tk.Canvas(self, highlightthickness=0, height=260,
                           background=theme.PANEL)
        scroll = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        inner.bind("<Configure>",
                   lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        for row, param in enumerate(self.params):
            self._field(inner, row, param, values.get(param.name,
                                                      param.default))

    def _field(self, parent, row, param, value):
        label = param.label
        if param.unit:
            label += "  [%s]" % param.unit
        ttk.Label(parent, text=label).grid(row=row * 2, column=0, sticky="ne",
                                           padx=(0, 8), pady=(6, 0))

        if param.kind == "bool":
            var = tk.BooleanVar(value=bool(value))
            widget = ttk.Checkbutton(parent, variable=var,
                                     command=self._changed)
        elif param.kind == "choice":
            var = tk.StringVar(value=str(value))
            widget = ttk.Combobox(parent, textvariable=var, width=30,
                                  values=list(param.choices), state="readonly")
            widget.bind("<<ComboboxSelected>>", lambda e: self._changed())
        elif param.kind in ("text", "table") and param.name in self.MULTILINE:
            widget = tk.Text(parent, width=34, height=4, wrap="none")
            theme.style_text(widget, self.fonts)
            widget.insert("1.0", self._as_text(param, value))
            var = None
        else:
            var = tk.StringVar(value=self._as_text(param, value))
            widget = ttk.Entry(parent, textvariable=var, width=32)
            var.trace_add("write", lambda *a: self._changed())

        widget.grid(row=row * 2, column=1, sticky="w", pady=(6, 0))
        self.widgets[param.name] = (param, var, widget)

        if param.help:
            ttk.Label(parent, text=param.help, style="Muted.TLabel",
                      wraplength=420, justify="left").grid(
                row=row * 2 + 1, column=1, sticky="w", pady=(1, 0))

    @staticmethod
    def _as_text(param, value):
        if value is None:
            return ""
        if param.kind == "table":
            pairs = value if isinstance(value, (list, tuple)) else []
            return "\n".join("%g, %g" % (float(a), float(b)) for a, b in pairs)
        if param.kind in ("float", "int"):
            try:
                return ("%g" % float(value))
            except (TypeError, ValueError):
                return str(value)
        return str(value)

    def _changed(self):
        if self.on_change:
            self.on_change()

    def values(self):
        """
        What the fields say, coerced - or None with `error` set.

        Refusing the whole set rather than silently dropping the bad field:
        a study that ran with one constant quietly reverted to its default is
        the failure this whole exercise is about.
        """
        self.error = None
        out = {}
        for name, (param, var, widget) in self.widgets.items():
            raw = (widget.get("1.0", "end-1c") if var is None
                   else var.get())
            if param.kind == "table":
                try:
                    out[name] = self._parse_table(raw)
                except ValueError as problem:
                    self.error = "%s: %s" % (param.label, problem)
                    return None
                continue
            if param.kind in ("float", "int") and str(raw).strip() == "":
                out[name] = param.default
                continue
            try:
                out[name] = param.coerce(raw)
            except (ValueError, TypeError) as problem:
                self.error = "%s: %s" % (param.label, problem)
                return None
        return out

    @staticmethod
    def _parse_table(raw):
        points = []
        for number, line in enumerate(str(raw).splitlines(), 1):
            text = line.split("#", 1)[0].strip()
            if not text:
                continue
            parts = [bit for bit in text.replace(",", " ").split() if bit]
            if len(parts) != 2:
                raise ValueError("line %d is not a time and a value" % number)
            try:
                points.append((float(parts[0]), float(parts[1])))
            except ValueError:
                raise ValueError("line %d is not two numbers" % number)
        return points


class MethodDialog(tk.Toplevel):
    """How well, and by which code - described by consequence, not algorithm."""

    def __init__(self, parent, domain):
        super().__init__(parent)
        cap = domain.cap()
        self.title(cap.label if cap else domain.capability)
        self.resizable(False, False)
        theme.style_dialog(self)
        # `result` is the method; `params` are its settings. Both, because
        # picking creep without saying which alloy is not picking creep.
        self.result = None
        self.params = dict(domain.params)
        self.domain = domain
        self.fonts = getattr(parent, "fonts", None)
        self.editor = None
        self.grab_set()

        ttk.Label(self, text=cap.question if cap else "", style="Heading.TLabel",
                  wraplength=520, justify="left").pack(anchor="w", padx=12,
                                                       pady=(12, 2))
        if cap and cap.off_means:
            ttk.Label(self, text=f"Leave it out and: {cap.off_means}.",
                      style="Muted.TLabel", wraplength=520,
                      justify="left").pack(anchor="w", padx=12, pady=(0, 8))

        self.tree = ttk.Treeview(self, columns=("tier", "cost", "state"),
                                 show="tree headings", selectmode="browse",
                                 height=6)
        for key, title, width in (("#0", "How", 330), ("tier", "Tier", 90),
                                  ("cost", "Cost", 70), ("state", "Can it run", 90)):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width)
        self.tree.pack(fill="both", expand=True, padx=12)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._show_limits())

        self.methods = cap.methods if cap else []
        for index, method in enumerate(self.methods):
            self.tree.insert("", "end", text=method.label,
                             values=(method.tier, method.cost,
                                     "yes" if method.ready()
                                     else "not built yet"))
            if method.id == domain.method:
                self.tree.selection_set(self.tree.get_children()[index])

        self.limits = ttk.Label(self, text="", style="Muted.TLabel",
                                wraplength=520, justify="left")
        self.limits.pack(anchor="w", padx=12, pady=(8, 0))

        self.settings = ttk.Frame(self)
        self.settings.pack(fill="both", expand=True, padx=12, pady=(8, 0))
        self.complaint = ttk.Label(self, text="", style="Danger.TLabel",
                                   wraplength=520, justify="left")
        self.complaint.pack(anchor="w", padx=12)

        buttons = ttk.Frame(self)
        buttons.pack(pady=12)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left",
                                                                     padx=6)
        ttk.Button(buttons, text="Use this one", style="Accent.TButton",
                   command=self._save).pack(side="left", padx=6)
        self._show_limits()

    def _selected(self):
        selection = self.tree.selection()
        if not selection:
            return None
        index = self.tree.index(selection[0])
        return self.methods[index] if index < len(self.methods) else None

    def _show_limits(self):
        method = self._selected()
        if method is None:
            self.limits.configure(text="")
            return
        bits = []
        if method.limits:
            bits.append("Will not tell you: " + method.limits)
        if method.engine:
            eng = g4catalog.engine(method.engine)
            mode = dict((m, l) for m, l, _h in g4catalog.USAGE_MODES).get(
                method.usage, method.usage)
            bits.append(f"Runs {eng.label if eng else method.engine} - "
                        f"{mode.lower()}.")
        if not method.ready():
            bits.append("Not built yet: this is described here so you can "
                        "see it exists, but nothing can work it out.")
        self.limits.configure(text="  ".join(bits))
        self._show_settings(method)

    def _show_settings(self, method):
        """The chosen method's own constants, as fields.

        Rebuilt on every change of selection, because two methods for the same
        capability rarely share a knob - a Norton creep law and a Larson-Miller
        one have nothing in common but the answer they give.
        """
        if self.editor is not None:
            self.editor.destroy()
            self.editor = None
        self.complaint.configure(text="")
        if method is None:
            return
        # Values already set survive where the new method also has that knob.
        self.editor = ParamEditor(self.settings, method.params, self.params,
                                  self.fonts)
        self.editor.pack(fill="both", expand=True)

    def _save(self):
        method = self._selected()
        if method is None:
            return
        if self.editor is not None:
            values = self.editor.values()
            if values is None:
                self.complaint.configure(text=self.editor.error)
                return
            # Merged rather than replaced: anything this method does not
            # declare belongs to whoever set it, and dropping it here is how a
            # study built in Python loses its constants by being looked at.
            self.params.update(values)
        self.result = method.id
        self.destroy()


def _by_body(boundary, bodies):
    """A boundary map as {body: {face: value}}, however it was written.

    A connection covering one body names its faces directly; one covering
    several must say which body each face belongs to. Both shapes are read
    here so the editor can show either - which one, by the test every reader
    of the key asks (`g4native.boundary_by_body`); one that mixes them is
    shown as faces, and the connection's check says what is wrong with it.
    """
    import g4native
    try:
        by_body = g4native.boundary_by_body(boundary)
    except ValueError:
        by_body = False
    if by_body:
        return {body: dict(faces) for body, faces in boundary.items()}
    return {body: dict(boundary) for body in bodies}


class UsageDialog(tk.Toplevel):
    """How an external code earns its keep. Three answers, one code."""

    def __init__(self, parent, use, spec=None):
        super().__init__(parent)
        self.spec = spec
        eng = use.spec()
        self.title(eng.label if eng else use.engine)
        self.resizable(False, False)
        theme.style_dialog(self)
        self.result = None
        self.params = dict(use.params)
        self.grab_set()

        self.var = tk.StringVar(value=use.usage)
        available = eng.mode_ids() if eng else [use.usage]
        for mode, label, hint in g4catalog.USAGE_MODES:
            if mode not in available:
                continue
            ttk.Radiobutton(self, text=label, value=mode,
                            variable=self.var).pack(anchor="w", padx=14,
                                                    pady=(10, 0))
            ttk.Label(self, text=hint, style="Muted.TLabel", wraplength=460,
                      justify="left").pack(anchor="w", padx=34)
            produced = ", ".join(eng.produces(mode)) if eng else ""
            if produced:
                ttk.Label(self, text=f"Gives you: {produced}",
                          style="Muted.TLabel").pack(anchor="w", padx=34,
                                                     pady=(0, 4))
        if eng and eng.note:
            ttk.Label(self, text=eng.note, style="Muted.TLabel", wraplength=460,
                      justify="left").pack(anchor="w", padx=14, pady=(10, 0))

        ttk.Label(self, text="Solver connection JSON (native engine settings)").pack(anchor="w", padx=14, pady=(10, 0))
        self.config_var = tk.StringVar(value=use.params.get("config", ""))
        config_row = ttk.Frame(self)
        config_row.pack(fill="x", padx=14)
        ttk.Entry(config_row, textvariable=self.config_var, width=58).pack(side="left", fill="x", expand=True)
        ttk.Button(config_row, text="Browse", command=self._browse_config).pack(side="left", padx=6)
        ttk.Button(config_row, text="Check", command=self._check_connection).pack(side="left")
        # Whether the solver behind this connection can actually be reached.
        # Asked of the adapter, never stored: an engine that was installed when
        # the study was written is not necessarily installed now, and a
        # remembered "yes" is the answer most likely to be wrong.
        self.status = ttk.Label(self, text="", style="Muted.TLabel",
                                wraplength=560, justify="left")
        self.status.pack(anchor="w", padx=14, pady=(4, 0))
        self.use = use
        self._build_backend(use)
        self._build_boundaries(use)
        buttons = ttk.Frame(self)
        buttons.pack(pady=12)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left",
                                                                     padx=6)
        ttk.Button(buttons, text="Use this way", style="Accent.TButton",
                   command=self._save).pack(side="left", padx=6)

    def _build_backend(self, use):
        """Who solves it, where the bridge offers a choice.

        `meshfem` does: CalculiX from a deck it writes, or the app's own
        finite-element backend in process. The choice belongs on this page
        rather than only inside the connection file, for the reason the held
        faces do - a person setting up a study should be able to see it and
        change it without editing JSON - and it is written into the study's
        own settings, which override the file.
        """
        self.backend_var = None
        choices = self._backends(use)
        if not choices:
            return
        ttk.Label(self, text="Solved by").pack(anchor="w", padx=14,
                                               pady=(10, 0))
        first = next(iter(choices))
        current = first
        try:
            import g4engine
            options = g4engine.make_adapter(use.engine, "probe",
                                            dict(use.params)).options()
            current = str(options.get("backend", first)).lower()
        except Exception:
            pass
        self.backend_var = tk.StringVar(
            value=current if current in choices else first)
        row = ttk.Frame(self)
        row.pack(anchor="w", padx=14)
        for name, label in choices.items():
            ttk.Radiobutton(row, text=label, value=name,
                            variable=self.backend_var,
                            command=self._check_connection).pack(side="left",
                                                                 padx=(0, 12))
        ttk.Label(self, text="The same mesh either way. CalculiX needs the "
                             "solver installed; the app's own backend needs "
                             "only scikit-fem, which it already has.",
                  style="Muted.TLabel", wraplength=460,
                  justify="left").pack(anchor="w", padx=14)

    @staticmethod
    def _backends(use):
        """{name: label} where this engine lets a study choose its solver."""
        try:
            import g4engine
            adapter = g4engine.make_adapter(use.engine, "probe", {})
        except Exception:
            return {}
        names = getattr(adapter, "BACKENDS", ())
        labels = {"calculix": "CalculiX", "g4fem": "the app's own backend"}
        return {name: labels.get(name, name) for name in names}

    def _build_boundaries(self, use):
        """Hold a named face at a temperature, for an engine that meshes.

        The faces come from each body's shape, which settles them before
        anything is meshed - so this works on a machine with no mesher
        installed, and it offers the names the solver will actually use rather
        than asking somebody to remember them.

        A face left blank is adiabatic. That is the solver's own default and
        it is said here, because "nothing" and "held at zero kelvin" look the
        same in an empty box and are not the same boundary condition.
        """
        self.boundary_vars = {}
        if not self._meshes(use) or self.spec is None:
            return
        import g4volmesh
        rows = []
        held = self._effective_boundaries(use)
        self.not_faces = set()
        for volume in g4placement.volumes(self.spec.config):
            name = volume.get("name")
            if use.params.get("where") and name not in use.params["where"]:
                continue
            faces = list(g4volmesh.face_names(volume))
            for face in faces:
                rows.append((name, face))
            # And what is held on it that is not one of its faces - a name
            # somebody has since changed or taken away. Shown, because it is
            # what would run; marked, because it can only be cleared.
            for face in sorted(held.get(name) or {}):
                if face not in faces:
                    rows.append((name, face))
                    self.not_faces.add((name, face))
        if not rows:
            return
        ttk.Label(self, text="Held faces (blank means insulated)").pack(
            anchor="w", padx=14, pady=(10, 0))
        # What would run if the study ran now: the connection file's settings
        # with the study's own on top. Showing only the overrides left a face
        # the file holds at 900 K looking untouched, and clearing a box
        # brought that 900 K back instead of insulating anything.
        bodies = {body for body, _face in rows}
        grid = ttk.Frame(self)
        grid.pack(fill="x", padx=14)
        for index, (body, face) in enumerate(rows):
            label = face if len(bodies) == 1 else f"{body} {face}"
            if (body, face) in self.not_faces:
                label += " (not a face)"
            ttk.Label(grid, text=label, width=16).grid(row=index // 3,
                                                       column=(index % 3) * 2,
                                                       sticky="w", pady=2)
            # Keyed by body as well as face. Two tubes both have a `side`,
            # and storing them under one key meant the second silently took
            # the first one's temperature.
            value = held.get(body, {}).get(face)
            var = tk.StringVar(value="" if value is None else str(value))
            self.boundary_vars[(body, face)] = var
            box = ttk.Entry(grid, textvariable=var, width=9)
            box.grid(row=index // 3, column=(index % 3) * 2 + 1, sticky="w",
                     padx=(0, 12))
            # Checked as it is left rather than on saving: two faces that meet
            # held at two temperatures is refused, and the place to find that
            # out is here, beside the boxes.
            box.bind("<FocusOut>", lambda _e: self._check_connection())
        ttk.Label(self, text="Kelvin, and what is shown is what will run - the "
                             "connection file's settings with yours on top. "
                             "Clearing a box insulates that face rather than "
                             "putting the file's value back.",
                  style="Muted.TLabel", wraplength=460,
                  justify="left").pack(anchor="w", padx=14, pady=(2, 0))
        # Which face keeps an edge two held faces share. Blank refuses two
        # faces that meet at two temperatures - a node has one - in either
        # backend; a list settles it the same way in both. Asked here because
        # this is where two such faces are filled in, and a rule kept only in
        # the connection file is one nobody filling these boxes can see.
        ttk.Label(self, text="Where two held faces meet at different "
                             "temperatures, the edge takes the first of").pack(
            anchor="w", padx=14, pady=(8, 0))
        self.precedence_var = tk.StringVar(
            value=_precedence_text(self._effective_precedence(use)))
        entry = ttk.Entry(self, textvariable=self.precedence_var, width=40)
        entry.pack(anchor="w", padx=14)
        entry.bind("<FocusOut>", lambda _e: self._check_connection())
        ttk.Label(self, text="Face names, first wins - 'x-, y-', or per body "
                             "'Block: x-, y-; Pin: side'. Blank refuses two "
                             "faces meeting at two temperatures.",
                  style="Muted.TLabel", wraplength=460,
                  justify="left").pack(anchor="w", padx=14, pady=(2, 0))

    def _effective_precedence(self, use):
        """The precedence that would run: the file's, with the study's on top."""
        try:
            import g4engine
            options = g4engine.make_adapter(use.engine, "probe",
                                            dict(use.params)).options()
        except Exception:
            options = dict(use.params)
        return options.get("edge_precedence") or []

    def _read_precedence(self):
        """The precedence box as the connection states it: a list, or by body."""
        return _precedence_from_text(
            getattr(self, "precedence_var", None) and self.precedence_var.get()
            or "")

    def _effective_boundaries(self, use):
        """{body: {face: kelvin}} as the solver would see it right now."""
        merged = {}
        try:
            import g4engine
            options = g4engine.make_adapter(use.engine, "probe",
                                            dict(use.params)).options()
        except Exception:
            options = dict(use.params)
        bodies = [v.get("name") for v in g4placement.volumes(self.spec.config)]
        for body, faces in _by_body(options.get("boundary") or {}, bodies).items():
            merged.setdefault(body, {}).update(faces)
        return merged

    @staticmethod
    def _meshes(use):
        """Whether this engine builds its own mesh, and so has named faces."""
        try:
            import g4engine
            adapter = g4engine.make_adapter(use.engine, "probe", {})
        except Exception:
            return False
        return "boundary" in getattr(adapter, "REQUIRED", ())

    def _read_boundaries(self):
        """{body: {face: kelvin}} from the boxes, exactly as they stand.

        An empty result is not "nothing to say": it is every face insulated,
        and it is written through as such. Dropping the setting instead would
        expose whatever the connection file holds, which is the opposite of
        what clearing a box looks like it does.
        """
        held = {}
        for (body, face), var in getattr(self, "boundary_vars", {}).items():
            text = var.get().strip()
            if not text:
                continue
            value = float(text)
            if not value > 0:
                raise ValueError(
                    f"{body} {face}: a held temperature is in kelvin and must "
                    f"be above zero. Leave it blank to insulate the face.")
            held.setdefault(body, {})[face] = value
        return held

    def _save(self):
        try:
            held = self._read_boundaries()
        except ValueError as error:
            messagebox.showerror("Boundary temperature", str(error), parent=self)
            return
        if getattr(self, "backend_var", None) is not None:
            self.params["backend"] = self.backend_var.get()
        if getattr(self, "boundary_vars", None):
            # Written whatever it says, empty included. The adapter refuses a
            # body with no held face, which is the right answer: a steady
            # conduction problem with every surface insulated has none.
            self.params["boundary"] = held
            # Likewise the precedence: blank written as blank, so a file's
            # own list does not come back once the box is cleared.
            self.params["edge_precedence"] = self._read_precedence()
        path = self.config_var.get().strip()
        if path:
            try:
                with open(path, encoding="utf-8") as stream:
                    config = json.load(stream)
                if not isinstance(config, dict):
                    raise ValueError("Connection settings must be a JSON object")
            except Exception as error:
                messagebox.showerror("Invalid connection file", str(error), parent=self)
                return
            self.params["config"] = path
        else:
            self.params.pop("config", None)
        self.result = self.var.get()
        self.destroy()

    def _browse_config(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("Connection JSON", "*.json")])
        if path:
            self.config_var.set(path)
            self._check_connection()

    def connection_report(self):
        """
        What this connection would do if the study ran now, as one line.

        The point is to fail here rather than at the end of a compile. A
        connection is a path to a file describing a solver that may not be
        installed, may be the wrong version, or may be missing the one key
        that matters, and every one of those reads as "it did not work" an
        hour later. The adapter already knows - `available()` is asked before
        a run - so it is asked here too, and what it says is shown verbatim.
        """
        params = dict(self.params)
        path = self.config_var.get().strip()
        if path:
            params["config"] = path
        else:
            params.pop("config", None)
        if getattr(self, "backend_var", None) is not None:
            params["backend"] = self.backend_var.get()
        if getattr(self, "boundary_vars", None):
            # The boxes as they stand, not as last saved: a conflict between
            # two faces is found while they are being filled in.
            try:
                params["boundary"] = self._read_boundaries()
            except ValueError as error:
                return False, str(error)
            params["edge_precedence"] = self._read_precedence()
            clash = _part_edges_clash(getattr(self, "spec", None),
                                      params["boundary"],
                                      params["edge_precedence"])
            if clash:
                return False, clash
        try:
            adapter = g4engine.make_adapter(self.use.engine, "check", params)
        except Exception as error:
            return False, str(error)
        try:
            usable, why = adapter.available()
        except Exception as error:
            return False, str(error)
        if not usable:
            return False, why
        produces = ", ".join(adapter.produces()) or "nothing declared"
        return True, f"ready. It can supply {produces}."

    def _check_connection(self):
        usable, detail = self.connection_report()
        self.status.configure(text=("Connected: " if usable else "Not usable yet: ") + detail,
                              foreground=theme.NEUTRAL if usable else theme.DANGER)


def _part_edges_clash(spec, held, precedence):
    """Two named faces of a CAD part that meet, held at two temperatures.

    The adapter's own check knows which faces of a box meet from their
    names. A part's names say nothing about where they are, so which of
    them share an edge is asked of OpenCASCADE (`g4cad.meeting_names`) -
    here, where the two numbers are being typed. Where the part cannot be
    opened on this machine nothing is said: each solve still refuses a
    clash on the mesh's own nodes.
    """
    import g4cad
    for volume in (g4placement.volumes(spec.config)
                   if spec is not None else []):
        body = volume.get("name")
        faces = held.get(body) or {}
        if volume.get("shape") not in g4cad.SHAPES or len(faces) < 2:
            continue
        try:
            pairs = g4cad.meeting_names(volume.get("params") or {}, body)
        except g4cad.CadError:
            continue
        ranked = (precedence.get(body) or [] if isinstance(precedence, dict)
                  else precedence or [])
        for first, second in pairs:
            if first not in faces or second not in faces:
                continue
            a, b = faces[first], faces[second]
            if abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b)):
                continue
            if first in ranked or second in ranked:
                continue
            return (f"{body}: the {first} and {second} faces meet - along an "
                    f"edge, or at a corner, which is a place too - and are "
                    f"held at {a:g} K and {b:g} K. One place "
                    f"has one temperature: hold them at the same one, "
                    f"leave one to exchange rather than hold, or say which "
                    f"keeps the edge in the box below.")
    return ""


def _precedence_text(stated):
    """A precedence as the engine page shows it."""
    if isinstance(stated, dict):
        return "; ".join(f"{body}: {', '.join(faces)}"
                         for body, faces in stated.items() if faces)
    return ", ".join(stated or [])


def _precedence_from_text(text):
    """What `_precedence_text` shows, read back: a list, or lists by body."""
    text = (text or "").strip()
    if not text:
        return []
    if ":" in text:
        found = {}
        for part in text.split(";"):
            if not part.strip():
                continue
            body, _, faces = part.partition(":")
            found[body.strip()] = [f.strip() for f in faces.split(",")
                                   if f.strip()]
        return found
    return [f.strip() for f in text.split(",") if f.strip()]


class PhenomenonDialog(tk.Toplevel):
    """
    Add something the resolver did not reach.

    Everything irrelevant to the system is greyed rather than hidden - a user
    looking for creep should find out that it is only offered for solids, not
    be left wondering where it went.
    """

    def __init__(self, parent, study, view):
        super().__init__(parent)
        self.title("Add a phenomenon")
        self.geometry("660x540")
        theme.style_dialog(self)
        self.view = view
        self.study = study
        self.result = None
        self.grab_set()

        ttk.Label(self, text="Everything the catalog knows about. Greyed entries "
                             "do not apply to any body in your system.",
                  style="Muted.TLabel", wraplength=620,
                  justify="left").pack(anchor="w", padx=12, pady=(12, 6))

        self.tree = ttk.Treeview(self, columns=("provides", "where"),
                                 show="tree headings", selectmode="browse")
        for key, title, width in (("#0", "Phenomenon", 280),
                                  ("provides", "Tells you", 190),
                                  ("where", "Applies to", 140)):
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width)
        self.tree.pack(fill="both", expand=True, padx=12)
        self.tree.tag_configure("na", foreground=theme.TEXT_FAINT)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._show())

        self.rows = []
        for field, label in g4catalog.FIELDS:
            caps = g4catalog.capabilities_in(field)
            if not caps:
                continue
            parent_id = self.tree.insert("", "end", text=label, open=True,
                                         values=("", ""))
            for cap in caps:
                where = [r.name for r in view.applicable(cap)]
                node = self.tree.insert(
                    parent_id, "end", text=cap.label,
                    values=(", ".join(cap.provides),
                            ", ".join(where) if where else "nothing here"),
                    tags=() if where else ("na",))
                self.rows.append((node, cap, where))

        self.hint = ttk.Label(self, text="", style="Muted.TLabel", wraplength=620,
                              justify="left")
        self.hint.pack(anchor="w", padx=12, pady=(8, 0))

        buttons = ttk.Frame(self)
        buttons.pack(pady=12)
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left",
                                                                     padx=6)
        ttk.Button(buttons, text="Add it", style="Accent.TButton",
                   command=self._save).pack(side="left", padx=6)

    def _selected(self):
        selection = self.tree.selection()
        if not selection:
            return None
        for node, cap, where in self.rows:
            if node == selection[0]:
                return cap, where
        return None

    def _show(self):
        picked = self._selected()
        if picked is None:
            self.hint.configure(text="")
            return
        cap, where = picked
        bits = [cap.question]
        if cap.off_means:
            bits.append(f"Leave it out and: {cap.off_means}.")
        if not where:
            bits.append(f"Nothing in your system matches '{cap.applies_when}'.")
        if not cap.any_implemented():
            bits.append("No method behind this is built yet.")
        self.hint.configure(text="  ".join(bits))

    def _save(self):
        picked = self._selected()
        if picked is not None and picked[1]:
            self.result = picked
            self.destroy()


class VaryDialog(tk.Toplevel):
    """What is not a single number: a range, a distribution, a free parameter."""

    def __init__(self, parent, study):
        super().__init__(parent)
        self.title("What varies")
        self.geometry("680x430")
        theme.style_dialog(self)
        self.study = study
        self.grab_set()

        spec = study.type_spec()
        ttk.Label(self, text=f"'{spec.label if spec else study.study_type}' needs "
                             f"something to vary. Point at a parameter of "
                             f"something in the model, or at a driver you stated.",
                  style="Muted.TLabel", wraplength=640,
                  justify="left").pack(anchor="w", padx=12, pady=(12, 6))

        self.tree = ttk.Treeview(self, columns=("detail",), show="tree headings",
                                 selectmode="browse", height=7)
        self.tree.heading("#0", text="Target")
        self.tree.heading("detail", text="How it varies")
        self.tree.column("#0", width=290)
        self.tree.column("detail", width=350)
        self.tree.pack(fill="both", expand=True, padx=12)

        form = ttk.Frame(self)
        form.pack(fill="x", padx=12, pady=(10, 0))
        self.target_var = tk.StringVar()
        ttk.Label(form, text="Target").grid(row=0, column=0, sticky="e", pady=3)
        ttk.Combobox(form, textvariable=self.target_var, values=self._targets(),
                     width=46).grid(row=0, column=1, sticky="w", padx=8)

        self.kind_var = tk.StringVar()
        labels, self._kind_map = _combo_values(g4study.Vary.KINDS)
        ttk.Label(form, text="How").grid(row=1, column=0, sticky="e", pady=3)
        ttk.Combobox(form, textvariable=self.kind_var, values=labels,
                     state="readonly", width=46).grid(row=1, column=1, sticky="w",
                                                      padx=8)
        self.kind_var.set(labels[0])

        self.low_var = tk.StringVar(value="0")
        self.high_var = tk.StringVar(value="1")
        self.steps_var = tk.StringVar(value="5")
        numbers = ttk.Frame(form)
        numbers.grid(row=2, column=1, sticky="w", padx=8, pady=3)
        for label, var in (("from", self.low_var), ("to", self.high_var),
                           ("steps / sd", self.steps_var)):
            ttk.Label(numbers, text=label, style="Muted.TLabel").pack(side="left")
            ttk.Entry(numbers, textvariable=var, width=9,
                      style="Data.TEntry").pack(side="left", padx=(4, 12))

        # Two uncertain inputs that came out of one fit are not independent,
        # and sampling them apart understates the spread where they reinforce.
        # Settable here rather than only from a study file, because a default
        # nobody can change is a default nobody knows they are accepting.
        self.tied_var = tk.StringVar()
        self.rho_var = tk.StringVar(value="0")
        ttk.Label(form, text="Moves with").grid(row=3, column=0, sticky="e",
                                                pady=3)
        tied = ttk.Frame(form)
        tied.grid(row=3, column=1, sticky="w", padx=8, pady=3)
        ttk.Combobox(tied, textvariable=self.tied_var,
                     values=[""] + [e.target for e in self.study.vary],
                     width=32).pack(side="left")
        ttk.Label(tied, text="rank corr.",
                  style="Muted.TLabel").pack(side="left", padx=(10, 4))
        ttk.Entry(tied, textvariable=self.rho_var, width=7,
                  style="Data.TEntry").pack(side="left")

        buttons = ttk.Frame(self)
        buttons.pack(pady=12)
        ttk.Button(buttons, text="Remove selected", style="Small.TButton",
                   command=self._remove).pack(side="left", padx=6)
        ttk.Button(buttons, text="Add", style="Accent.TButton",
                   command=self._add).pack(side="left", padx=6)
        ttk.Button(buttons, text="Done", command=self.destroy).pack(side="left",
                                                                    padx=6)
        self._refresh()

    def _targets(self):
        out = []
        for domain in self.study.domains:
            for name in domain.params:
                out.append(f"domains.{domain.capability}.params.{name}")
        for hole in self.study.open:
            if hole.answered() and not isinstance(hole.answer, str):
                out.append(f"open.{hole.quantity}.{hole.where}")
        out.append("schedule.t_end")
        return out

    def _refresh(self):
        self.tree.delete(*self.tree.get_children())
        for entry in self.study.vary:
            self.tree.insert("", "end", text=entry.target,
                             values=(entry.describe(),))
        # A correlation needs a partner that is already in the list, so the
        # choices are whatever has been added so far rather than a free text
        # box where a typo becomes an input nobody is sampling.
        for child in self.winfo_children():
            self._retarget(child)

    def _retarget(self, widget):
        if isinstance(widget, ttk.Combobox) and                 str(widget.cget("textvariable")) == str(self.tied_var):
            widget.configure(values=[""] + [e.target for e in self.study.vary])
        for child in widget.winfo_children():
            self._retarget(child)

    def _add(self):
        target = self.target_var.get().strip()
        if not target:
            messagebox.showerror(
                "What varies",
                "Choose something for the study to change between runs. "
                "Without it there is only one run, and nothing to compare.",
                parent=self)
            return
        try:
            low = float(self.low_var.get())
            high = float(self.high_var.get())
            steps = float(self.steps_var.get())
        except ValueError:
            messagebox.showerror(
                "What varies",
                "The range needs numbers. Give a low and a high, or a list of "
                "values separated by commas.", parent=self)
            return
        tied = self.tied_var.get().strip()
        try:
            rho = float(self.rho_var.get() or 0.0)
        except ValueError:
            rho = None
        if tied and (rho is None or not -1.0 <= rho <= 1.0):
            messagebox.showerror(
                "What varies",
                "A rank correlation runs from -1 to 1. Leave 'moves with' "
                "empty for an input that varies on its own.", parent=self)
            return
        self.study.vary.append(g4study.Vary(
            target=target, kind=self._kind_map.get(self.kind_var.get(), "range"),
            low=low, high=high, steps=int(steps), mean=(low + high) / 2.0,
            sd=steps, correlated_with=tied if rho else "",
            correlation=rho if tied else 0.0))
        self._refresh()

    def _remove(self):
        selection = self.tree.selection()
        if not selection:
            return
        index = self.tree.index(selection[0])
        if index < len(self.study.vary):
            del self.study.vary[index]
            self._refresh()


class RunDialog(tk.Toplevel):
    """
    Watching a model run.

    On its own thread, because an engine invocation can take minutes and a
    frozen window is indistinguishable from a crashed one. The log is what the
    engines write while working, which is the only sign of life a long
    subprocess gives.
    """

    def __init__(self, parent, plan, said=()):
        super().__init__(parent)
        self.title("Running")
        self.geometry("780x520")
        theme.style_dialog(self)
        self.plan = plan
        self.result = None
        self.outcome = None
        self._queue = queue.Queue()
        self._cancelled = False
        self._thread = None
        self.grab_set()

        ttk.Label(self, text=plan.study.title, style="Heading.TLabel").pack(
            anchor="w", padx=12, pady=(12, 0))
        ttk.Label(self, text="   ".join(plan.describe()), style="Muted.TLabel",
                  wraplength=740, justify="left").pack(anchor="w", padx=12,
                                                       pady=(2, 8))

        self.log = tk.Text(self, height=18, wrap="word")
        theme.style_text(self.log, parent.fonts)
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set, state="disabled")
        scroll.pack(side="right", fill="y")
        self.log.pack(fill="both", expand=True, padx=(12, 0))
        for tag, colour in (("ok", theme.NEUTRAL), ("bad", theme.DANGER),
                            ("dim", theme.TEXT_MUTED)):
            self.log.tag_configure(tag, foreground=colour)

        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=12, pady=10)
        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=240)
        self.progress.pack(side="left")
        self.stop_button = ttk.Button(bar, text="Stop", style="Stop.TButton",
                                      command=self._cancel)
        self.stop_button.pack(side="right")
        self.close_button = ttk.Button(bar, text="Close", command=self.destroy)
        # Once it has finished: the run written to disk (stage 7b, M1d) - to a
        # new folder in the runs folder, or to an empty one picked.
        self.save_in_button = ttk.Button(bar, text="Save this run in...",
                                         style="Small.TButton", command=self.save_run_in)
        self.save_button = ttk.Button(bar, text="Save this run", style="Small.TButton",
                                      command=self.save_run)
        self._saved_label = None

        self._say("Starting.", "dim")
        for line in said:              # what the plan runs with, e.g. Geant4's particle
            self._say(line, "dim")
        self.progress.start(12)
        self._thread = threading.Thread(target=self._work, daemon=True)
        self._thread.start()
        self.after(80, self._poll)

    # -- the worker ----------------------------------------------------------
    def _work(self):
        try:
            # Always through the study executor, even for a single run: one run
            # is what a `transient` study happens to be, not a special case.
            outcome = g4studytypes.run_study(
                self.plan.study, self.plan.spec, runtime=self.plan.runtime_config,
                log=lambda line: self._queue.put(("log", line)),
                cancel=lambda: self._cancelled)
            self._queue.put(("done", outcome))
        except Exception as e:
            self._queue.put(("failed", f"{type(e).__name__}: {e}"))

    def _poll(self):
        try:
            while True:
                kind, payload = self._queue.get_nowait()
                if kind == "log":
                    self._say(str(payload), "dim")
                elif kind == "done":
                    self._finished(payload)
                    return
                elif kind == "failed":
                    self._say(payload, "bad")
                    self._stop_ui()
                    return
        except queue.Empty:
            pass
        self.after(80, self._poll)

    def _finished(self, outcome):
        """
        Report what the study made of its runs, then what one run says.

        Both, because they answer different questions: the study's own summary
        is the answer to "how sure are you" or "which input matters", and no
        single run contains it.
        """
        self.outcome = outcome
        best = outcome.best()
        self.result = best.result if best else None
        self._stop_ui()

        spec = g4catalog.study_type(outcome.study_type)
        self._say("\n%s: %d run%s."
                  % (spec.label if spec else outcome.study_type,
                     len(outcome.runs), "" if len(outcome.runs) == 1 else "s"),
                  "ok")
        for line in outcome.describe():
            self._say("   " + line,
                      "bad" if "fail" in line.lower() else "dim")

        if self.result is None:
            self._say("\nNo run produced an answer.", "bad")
            return
        # The run this window reports is the one a save writes - stopped or
        # not, its record keeps `cancelled` (Gate's answers to M1d's plan).
        self._saved_label = best.label if len(outcome.runs) > 1 else None
        self.save_button.pack(side="right", padx=(0, 6))
        self.save_in_button.pack(side="right", padx=(0, 6))
        if self.result.cancelled:
            self._say("\nStopped before the end. The numbers below are where "
                      "it got to, not an answer.", "bad")
        elif len(outcome.runs) == 1:
            self._say("\nFinished in %.1f s, %d steps."
                      % (self.result.wall_time, self.result.steps), "ok")
        if self.result.stiff_warning:
            self._say("The integration reported unresolved stiffness.", "bad")
        for message in self.result.messages:
            self._say(message, "bad" if "non-finite" in message.lower() else "dim")

        self._say("\nWhat you asked, from %s:"
                  % ("the run" if len(outcome.runs) == 1 else best.label), "ok")
        # The run reported ran on its own copy of the study, its assignments
        # applied: its own plan judges it here, and a save records it - never
        # the plan this window was opened with (M1d's review 1, AA1). Of a
        # single run that plan is the run's; of several, a run whose own plan
        # is refused or not held is not judged here, and that is said
        # (Frontend's read, F1).
        ran = self.plan if len(outcome.runs) == 1 else None
        try:
            ran = getattr(best, "plan", None) or ran
        except g4studytypes.RunPlanError as error:
            ran = None
            self._say("   " + str(error), "bad")
        if ran is None:
            self._say("   Not judged here: the run reported does not hold the plan it "
                      "ran on.", "bad")
            return
        for goal in ran.study.goals:
            for line in _goal_answer(ran, self.result, goal):
                self._say("   " + line)

    def _stop_ui(self):
        self.progress.stop()
        self.progress.pack_forget()
        self.stop_button.pack_forget()
        self.close_button.pack(side="right")

    def _cancel(self):
        self._cancelled = True
        self._say("Stopping after the current step...", "bad")

    # -- saving it (stage 7b, M1d) -------------------------------------------
    def save_run(self):
        """The run, to a new folder in the runs folder. True if written."""
        return self._save_to(None)

    def save_run_in(self, folder=None):
        """The run, to an empty folder picked. True if written."""
        if folder is None:
            folder = filedialog.askdirectory(
                parent=self, title="Save this run in - an empty folder",
                initialdir=g4runfile.runs_folder(), mustexist=False)
            if not folder:
                return False
        return self._save_to(folder)

    def _save_to(self, folder):
        try:
            run = g4studytypes.run_of(self.result)
            ran = None if run is None else run.plan
            if ran is None:
                raise g4runfile.SavedRunError(
                    "the run reported does not hold the plan it ran on, and a saved "
                    "run is recorded as the run it was, never as another: it is not saved")
            within = (g4runfile.within_of(run.label, run.assignments, self.plan)
                      if self._saved_label else None)
            saved = g4runfile.save(ran, self.result, folder, within)
        except (g4runfile.SavedRunError, g4studytypes.RunPlanError, OSError) as error:
            self._say(str(error), "bad")
            messagebox.showerror("Save this run", str(error), parent=self)
            return False
        self._say(saved.said, "ok")
        if self._saved_label:
            self._say(f"Of this study's runs, the run saved is {self._saved_label}, "
                      f"the one reported above.", "dim")
        return True

    def _say(self, text, tag="dim"):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n", tag)
        self.log.see("end")
        self.log.configure(state="disabled")


class SavedRunDialog(tk.Toplevel):
    """
    A saved run, read back (stage 7b, M1d): what it was, what is said of it
    now, and its goals judged by the limits it recorded - never by a limit
    derived today. From here it is compared with another saved run on the
    one mesh both hold. Every sentence is g4runfile's, g4study's or
    g4meshfield's own.
    """

    STOPPED = ("Stopped before the end. The numbers below are where it got to, "
               "not an answer.")
    FINALS = "the finals"

    def __init__(self, parent, saved):
        super().__init__(parent)
        self.title("A saved run")
        self.geometry("820x680")
        theme.style_dialog(self)
        self.saved = saved
        self.second = None
        self.busy = False
        self._choices, self._times = {}, {}
        self._queue = queue.Queue()

        study = saved.study or {}
        record = saved.record
        ttk.Label(self, text=study.get("title") or "(an untitled study)",
                  style="Heading.TLabel").pack(anchor="w", padx=12, pady=(12, 0))
        # The record's app is {"commit", "changed", "said"} (g4runfile.app_commit):
        # its commit is shown here, its sentence with the others below.
        app = record.get("app")
        app = app if isinstance(app, dict) else {"commit": app}
        commit = str(app.get("commit") or "not recorded")
        self._app_said = str(app.get("said") or "")
        self.saved_line = ttk.Label(
            self, text=f"Saved {record.get('saved_at')}, app "
                       f"{commit[:12] if len(commit) == 40 else commit}, "
                       f"from {record.get('folder')}",
            style="Muted.TLabel", wraplength=780, justify="left")
        self.saved_line.pack(anchor="w", padx=12, pady=(2, 8))

        self.log = self._text(height=16)
        self._fill(study)

        box = ttk.Frame(self)
        box.pack(fill="x", padx=12, pady=(8, 0))
        top = ttk.Frame(box)
        top.pack(fill="x")
        ttk.Button(top, text="Compare with another saved run...", style="Small.TButton",
                   command=self.compare_with).pack(side="left")
        self.compared_with = ttk.Label(top, text="", style="Muted.TLabel")
        self.compared_with.pack(side="left", padx=(8, 0))
        pick = ttk.Frame(box)
        pick.pack(fill="x", pady=(6, 0))
        ttk.Label(pick, text="What").pack(side="left")
        self.what_var = tk.StringVar()
        self.what_combo = ttk.Combobox(pick, textvariable=self.what_var, state="readonly",
                                       width=26, values=[])
        self.what_combo.pack(side="left", padx=(6, 12))
        self.what_combo.bind("<<ComboboxSelected>>", lambda e: self._what_changed())
        ttk.Label(pick, text="When").pack(side="left")
        self.when_var = tk.StringVar()
        self.when_combo = ttk.Combobox(pick, textvariable=self.when_var, state="readonly",
                                       width=16, values=[])
        self.when_combo.pack(side="left", padx=(6, 0))
        share = ttk.Frame(box)
        share.pack(fill="x", pady=(6, 0))
        ttk.Label(share, text="Share where the second is above the first by more "
                              "than").pack(side="left")
        self.share_var = tk.StringVar()
        ttk.Entry(share, textvariable=self.share_var, width=10,
                  style="Data.TEntry").pack(side="left", padx=(6, 0))
        self.share_unit = ttk.Label(share, text="", style="Muted.TLabel")
        self.share_unit.pack(side="left", padx=(6, 0))
        ttk.Label(share, text="blank: not asked", style="Muted.TLabel").pack(
            side="left", padx=(6, 0))
        self.compare_button = ttk.Button(share, text="Compare", style="Accent.TButton",
                                         command=self.compare)
        self.compare_button.pack(side="right")
        self.compare_button.state(["disabled"])
        self.message = ttk.Label(box, text="", style="Muted.TLabel",
                                 foreground=theme.DANGER, wraplength=780, justify="left")
        self.message.pack(anchor="w", pady=(4, 0))
        self.compare_text = self._text(height=7)

        ttk.Button(self, text="Close", command=self.destroy).pack(
            side="right", padx=12, pady=10)

    def _text(self, height):
        holder = ttk.Frame(self)
        holder.pack(fill="both", expand=True, padx=(12, 0))
        text = tk.Text(holder, height=height, wrap="word")
        theme.style_text(text, self.master.fonts)
        scroll = ttk.Scrollbar(holder, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scroll.set, state="disabled")
        scroll.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        for tag, colour in (("ok", theme.NEUTRAL), ("bad", theme.DANGER),
                            ("dim", theme.TEXT_MUTED)):
            text.tag_configure(tag, foreground=colour)
        return text

    @staticmethod
    def _write(widget, lines):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        for line, tag in lines:
            widget.insert("end", line + "\n", tag)
        widget.configure(state="disabled")

    def _fill(self, study):
        lines = []
        if self.saved.cancelled:
            lines.append((self.STOPPED, "bad"))
        said = list(self.saved.said) + ([self._app_said] if self._app_said else [])
        if said:
            lines.append(("Said on opening:", "ok"))
            lines.extend(("   " + sentence, "dim") for sentence in said)
        if getattr(self.saved, "within", None) is None:
            # A run of a study of several runs says where it sat among the
            # sentences above (M1d's review 1, AA1); one that does not:
            lines.append(("Within its study: " + g4runfile.within_none(
                self.saved.record.get("version")), "dim"))
        lines.append(("\nWhat you asked, as this run was judged:", "ok"))
        bodies = sorted((study.get("model") or {}).get("regions") or {})
        for data in study.get("goals") or []:
            goal = g4study.Goal.from_dict(data)
            lines.extend(("   " + line, "") for line in
                         _goal_answer(None, self.saved, goal, bodies=bodies))
        self._write(self.log, lines)

    # -- comparing --------------------------------------------------------
    @staticmethod
    def _held(run):
        held = sorted({f"{q} in {b}" for q, b, _n in g4runfile.comparable(run, run)})
        return ", ".join(held) or "none"

    def compare_with(self, folder=None):
        """Read another saved run and offer what both hold. True if there is
        something to compare."""
        if folder is None:
            folder = filedialog.askdirectory(parent=self, title="Compare with another "
                                             "saved run", initialdir=g4runfile.runs_folder(),
                                             mustexist=True)
            if not folder:
                return False
        self.message.configure(text="")
        try:
            second = g4runfile.load(folder)
        except (g4runfile.SavedRunError, OverflowError) as error:
            self.message.configure(text=str(error))
            return False
        pairs = g4runfile.comparable(self.saved, second)
        self.second = second if pairs else None
        self.compared_with.configure(text=f"with {second.record.get('folder')}")
        if not pairs:
            self.what_combo.configure(values=[])
            self.compare_button.state(["disabled"])
            self.message.configure(
                text=f"The two runs hold no field on a mesh under one name: this run "
                     f"holds {self._held(self.saved)}; the other {self._held(second)}.")
            return False
        self._choices = {f"{q} in {b}": (q, b, name) for q, b, name in pairs}
        self.what_combo.configure(values=list(self._choices))
        self.what_var.set(next(iter(self._choices)))
        self._what_changed()
        self.compare_button.state(["!disabled"])
        return True

    def _what_changed(self):
        quantity, _body, name = self._choices[self.what_var.get()]
        theirs = {t for t, _f in self.second.fields.get(name, [])}
        self._times = {self.FINALS: "final"}
        for t, _f in self.saved.fields.get(name, []):
            if t in theirs:
                label = f"t = {t:g} s"
                if self._times.get(label, t) != t:
                    label = f"t = {t!r} s"
                self._times[label] = t
        self.when_combo.configure(values=list(self._times))
        self.when_var.set(self.FINALS)
        entry = g4catalog.quantity(quantity)
        self.share_unit.configure(text=entry.unit if entry is not None else "")

    def compare(self):
        """The second run minus this one, on a worker thread: the first call
        reads both meshes' fingerprints, seconds at a million points."""
        if self.second is None or self.busy:
            return
        choice = self._choices.get(self.what_var.get())
        if choice is None:
            self.message.configure(text="Pick what to compare.")
            return
        quantity, body, _name = choice
        when = self._times.get(self.when_var.get(), "final")
        text = self.share_var.get().strip()
        level = None
        if text:
            try:
                level = float(text)
            except ValueError:
                level = None
            if level is None or not math.isfinite(level):
                self.message.configure(text=f"{text!r} is not a number")
                return
        entry = g4catalog.quantity(quantity)
        unit = entry.unit if entry is not None else ""
        self.message.configure(text="")
        self._write(self.compare_text, [("Comparing...", "dim")])
        self.busy = True
        self.compare_button.state(["disabled"])
        threading.Thread(target=self._compare_work, daemon=True,
                         args=(quantity, body, when, level, unit)).start()
        self.after(50, self._poll)

    def _compare_work(self, quantity, body, when, level, unit):
        import g4meshfield
        try:
            found = g4runfile.compare(self.saved, self.second, quantity, body, when)
            lines = [found.said + "."]
            for which, word in (("max", "largest"), ("min", "smallest")):
                place = g4meshfield.extreme(found.difference, which)
                lines.append(f"The {word} difference: {place.describe(unit)}")
            if level is not None:
                measure, low, high, whole = g4meshfield.over(found.difference, level)
                share = f" ({measure / whole * 100:.3g} %)" if whole else ""
                lines.append(
                    f"Where the second is above the first by more than {level:g}"
                    f"{(' ' + unit) if unit else ''}: {measure:.6g} of {whole:.6g}{share}, "
                    f"between {low:.6g} and {high:.6g}, in the mesh's own measure")
            self._queue.put(("done", lines))
        except (g4runfile.SavedRunError, g4meshfield.MeshFieldError) as error:
            self._queue.put(("refused", str(error)))
        except Exception as error:          # said, never a window left waiting
            self._queue.put(("refused", f"{type(error).__name__}: {error}"))

    def _poll(self):
        try:
            kind, payload = self._queue.get_nowait()
        except queue.Empty:
            self.after(50, self._poll)
            return
        self.busy = False
        self.compare_button.state(["!disabled"])
        if kind == "done":
            self._write(self.compare_text, [(line, "") for line in payload])
        else:
            self._write(self.compare_text, [])
            self.message.configure(text=payload)


def _goal_answer(plan, result, goal, bodies=None):
    """What the run says about one goal, in the words the goal was asked in.
    A goal that names no body asks every body: the plan's, or `bodies` - a
    saved run's own study's (stage 7b, M1d), where there is no plan."""
    lines = [goal.ask or goal.describe()]
    # A share over a limit is a fraction, a volume over one is in the mesh's
    # measure (stage 7); and the criterion such a goal names is its limit, not
    # a verdict on the share.
    unit = g4studytypes.goal_unit(goal)
    unit = f" {unit}" if unit else ""
    where = goal.where or (list(bodies) if bodies is not None
                           else [r.name for r in plan.coupled.regions])
    # The limit the run was judged by: yours, else the body's own where it
    # follows the material (stage 7b, M0b), else the criterion - for a saved
    # run, the one it recorded (M1c, g4study.goal_limit); and which were shown
    # beside it, not judged, said where yours is stated.
    limit = g4study.goal_limit(goal, result)
    if limit.said:
        lines.append(f"   {limit.said}")
    crit = None if g4studytypes.is_share(goal) else limit.judged
    for region in where:
        # The study types' rule, the one a goal is read by (stage 6b, M2's
        # first review, X1: this page kept a second copy of it, which the
        # delimiting did not reach - 15 of 12,635 pairs read differently).
        name = g4studytypes.goal_signal(result, goal, region)
        if name is None:
            lines.append(f"   {region}: nothing in the model computed this.")
            continue
        try:
            # From its first answer (`g4studytypes.answered`, stage 7).
            _times, history = g4studytypes.answered(result, name)
            if not history or not all(math.isfinite(v) for v in history):
                lines.append(f"   {region}: undefined/non-finite results; "
                             "no numerical answer or criterion verdict.")
                continue
            value = history[-1]
            highest = max(history)
        except KeyError:
            lines.append(f"   {region}: not recorded.")
            continue
        text = f"   {region}: {value:.6g}{unit} at the end, sampled maximum {highest:.6g}"
        if crit is not None:
            limit, worst = crit.value, (highest if crit.compare == "max" else
                                        result.minimum(name))
            passed = worst <= limit if crit.compare == "max" else worst >= limit
            margin = abs(limit - worst)
            text += (f"   -   {'PASS at recorded samples' if passed else 'FAIL'} against "
                     f"{crit.label} ({limit:g}{unit}), margin {margin:.4g}")
        lines.append(text)
        lines.extend(f"      {what}: {said}"
                     for what, said in g4studytypes.goal_account(result, goal, region))
    return lines


def _quantity_of(name):
    """Read a recorded signal's name back into (quantity, body), or (None, None).

    Two conventions turn up: state variables are recorded as `model:Body:T` and
    output ports as `block.quantity@Body`. Both are worth offering as something
    to tint by, so both are understood here rather than in three places. A
    state is read under the quantity it is where `g4studytypes.STATE_NAMES`
    knows its short name (`n` is `neutron_power`), and under its own name
    otherwise - a body's own states are what there is to colour it by: the
    nuclides of a repository, a cell's C1 to C6, a plate's T1 to T20. What
    used to colour another body by another quantity was the undelimited match
    behind them, mended in `g4studytypes.series_for` (M2's first review, X1);
    with it delimited, `model:Core:n` answers `n` on Core and nothing answers
    it on Rod (M2's second review, Y1: dropping them cost 25 of the 27 studies
    their offers and bought nothing)."""
    if "@" in name:
        left, region = name.rsplit("@", 1)
        return left.split(".")[-1], region
    parts = name.split(":")
    if len(parts) == 3:
        _block, region, state = parts
        for quantity, short in g4studytypes.STATE_NAMES.items():
            if short == state:
                return quantity, region
        return state, region
    return None, None
