"""
g4llmui.py - the window where you say in a paragraph what you want to know.

One dialog with two halves. The top half is what you say and which model reads
it; the bottom half is what it made of that, and nothing is changed until you
have read the second half and pressed the button.

That order is the whole point. Everything else in the app changes the model the
moment you click, because everything else is a direct instruction. This is not:
it is a guess by a machine that was not there when the system was designed, so
it is shown as a proposal with its own corrections listed underneath, and the
user is the one who applies it.

It can stage bodies and their contents as well as interview answers.  The
existing model is supplied to the local model, and the resulting clone is
drawn beside the textual proposal.  Neither clone reaches the live workspace
until the user presses Apply proposal.

The reading happens on a thread, for the same reason the run does - a local 7B
model can take tens of seconds for each focused stage on a laptop, and a frozen
window looks exactly like a hang.
"""

import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox

import g4autofill
import g4llm
import g4preview
import theme

MODULE_VERSION = 4

EXAMPLE = (
    "This pipe carries water at 300 C and 155 bar and sits in a gamma field of "
    "about 10 Gy/s. I want to know whether the wall stays below its yield "
    "stress over twenty years, and how much hydrogen the radiolysis makes. "
    "Numbers I will have to defend."
)


class AutofillDialog(tk.Toplevel):
    """Describe it in words; read back what that means; then apply it."""

    def __init__(self, parent, spec, study):
        super().__init__(parent)
        self.title("Describe it in words")
        self.geometry("1180x820")
        theme.style_dialog(self)
        self.fonts = parent.fonts
        self.spec = spec
        self.study = study
        self.draft = None
        self.applied = False

        self._queue = queue.Queue()
        self._thread = None
        self._cancelled = False
        self.settings = g4llm.load_settings()

        self._build()
        self.grab_set()
        self.after(120, self._first_look)

    # ==================================================================
    # Layout
    # ==================================================================
    def _build(self):
        head = ttk.Frame(self)
        head.pack(fill="x", padx=14, pady=(12, 0))
        ttk.Label(head, text="Describe the model and what you want to find out",
                  style="Heading.TLabel").pack(anchor="w")
        ttk.Label(head, text="A model running on this machine reads it and "
                             "can propose bodies, materials, and interview "
                             "answers: the kind of study, how "
                             "defensible it has to be, what you want to know, "
                             "what the system is under, over how long, and by "
                             "which method. The proposal is checked and shown "
                             "here first. Nothing changes until you press "
                             "Apply proposal.",
                  style="Muted.TLabel", wraplength=1140,
                  justify="left").pack(anchor="w", pady=(2, 0))

        self._build_model_bar()

        # -- what the user says ---------------------------------------------
        ttk.Label(self, text="In your own words", style="Field.TLabel").pack(
            anchor="w", padx=14, pady=(12, 4))
        self.entry = tk.Text(self, height=7, wrap="word")
        theme.style_text(self.entry, self.fonts)
        self.entry.pack(fill="x", padx=14)
        self.entry.insert("1.0", EXAMPLE)
        self.entry.tag_add("example", "1.0", "end")
        self.entry.tag_configure("example", foreground=theme.TEXT_FAINT)
        self.entry.bind("<FocusIn>", self._clear_example, add="+")
        self._example_showing = True

        # What it will be reading against. Shown rather than assumed, because
        # every goal it writes has to name one of these and there is no way to
        # tell from the review whether it picked the right body unless you can
        # see which bodies there were.
        ttk.Label(self, text=self._bodies_note(), style="Muted.TLabel",
                  wraplength=1140, justify="left").pack(anchor="w", padx=14,
                                                       pady=(8, 0))

        # -- what came back --------------------------------------------------
        theme.hairline(self).pack(fill="x", pady=(12, 0))
        holder = ttk.Panedwindow(self, orient="horizontal")
        holder.pack(fill="both", expand=True, padx=14, pady=(10, 0))
        words = ttk.Frame(holder)
        picture = ttk.Frame(holder)
        holder.add(words, weight=3)
        holder.add(picture, weight=2)
        # Made inside the pane they show in: made on the dialog before it and
        # packed in_ it, they stacked below the pane, which covered them - the
        # review was never on screen (found by the real window, 4 October).
        self.out = tk.Text(words, height=16, wrap="word")
        theme.style_text(self.out, self.fonts)
        scroll = ttk.Scrollbar(words, orient="vertical", command=self.out.yview)
        self.out.configure(yscrollcommand=scroll.set, state="disabled")
        scroll.pack(side="right", fill="y")
        self.out.pack(fill="both", expand=True)
        self.preview_title = tk.StringVar(value="Current model")
        view_bar = ttk.Frame(picture)
        view_bar.pack(fill="x", padx=(10, 0), pady=(0, 4))
        ttk.Label(view_bar, textvariable=self.preview_title,
                  style="Field.TLabel").pack(side="left")
        ttk.Button(view_bar, text="3D", style="Small.TButton",
                   command=lambda: self.model_preview.set_mode("3d")).pack(
                       side="right")
        ttk.Button(view_bar, text="2D", style="Small.TButton",
                   command=lambda: self.model_preview.set_mode("2d")).pack(
                       side="right", padx=(0, 4))
        self.model_preview = g4preview.GeometryPreview(
            picture, self.fonts, width=420, height=330)
        self.model_preview.pack(fill="both", expand=True, padx=(10, 0))
        self.model_preview.show(self.spec.config)
        for tag, colour, font in (
                ("head", theme.BEAM, self.fonts.heading),
                ("draft", theme.POSITIVE, self.fonts.heading),
                ("body", theme.TEXT, None),
                ("dim", theme.TEXT_MUTED, None),
                ("warn", theme.POSITIVE, None),
                ("draft_line", theme.POSITIVE, None),
                ("bad", theme.DANGER, None),
                ("ok", theme.NEUTRAL, None)):
            if font:
                self.out.tag_configure(tag, foreground=colour, font=font,
                                       spacing1=8)
            else:
                self.out.tag_configure(tag, foreground=colour)

        # -- the buttons ------------------------------------------------------
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=14, pady=12)
        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=190)
        self.close_button = ttk.Button(bar, text="Close", command=self._close)
        self.close_button.pack(side="right")
        self.apply_button = ttk.Button(bar, text="Apply proposal",
                                       style="Accent.TButton",
                                       command=self._apply)
        self.apply_button.pack(side="right", padx=(0, 8))
        self.apply_button.state(["disabled"])
        self.read_button = ttk.Button(bar, text="Read it", style="Go.TButton",
                                      command=self._start)
        self.read_button.pack(side="right", padx=(0, 8))
        self.stop_button = ttk.Button(bar, text="Stop", style="Stop.TButton",
                                      command=self._cancel)

        self.protocol("WM_DELETE_WINDOW", self._close)

    def _build_model_bar(self):
        box = ttk.Labelframe(self, text="The model that reads it")
        box.pack(fill="x", padx=14, pady=(12, 0))
        row = ttk.Frame(box)
        row.pack(fill="x", padx=10, pady=(8, 4))

        self.provider_var = tk.StringVar(value=self.settings.provider)
        ttk.Label(row, text="Server", style="Field.TLabel").pack(side="left")
        ttk.Combobox(row, textvariable=self.provider_var,
                     values=g4llm.PROVIDERS, state="readonly", width=8).pack(
            side="left", padx=(6, 12))

        self.url_var = tk.StringVar(value=self.settings.base_url)
        ttk.Label(row, text="Address", style="Field.TLabel").pack(side="left")
        ttk.Entry(row, textvariable=self.url_var, width=30,
                  style="Data.TEntry").pack(side="left", padx=(6, 12))

        self.model_var = tk.StringVar(value=self.settings.model)
        ttk.Label(row, text="Model", style="Field.TLabel").pack(side="left")
        self.model_box = ttk.Combobox(row, textvariable=self.model_var,
                                      values=[], width=26)
        self.model_box.pack(side="left", padx=(6, 12))

        ttk.Button(row, text="Find one", style="Small.TButton",
                   command=self._discover).pack(side="left")
        ttk.Button(row, text="Test", style="Small.TButton",
                   command=self._test).pack(side="left", padx=(6, 0))

        self.model_status = ttk.Label(box, text="", style="Muted.TLabel",
                                      wraplength=840, justify="left")
        self.model_status.pack(anchor="w", padx=10, pady=(0, 8))

    # ==================================================================
    # Small state
    # ==================================================================
    def _bodies_note(self):
        """
        Which bodies the goals may point at.

        This never changes the geometry - the bodies and what fills them are
        described on the Molecules and Geometry steps, by the person who knows
        them. All this does is read their names, so a goal can be about one.
        """
        try:
            names = [r.name for r in self.spec.region_list()]
            filled = {r.name for r in self.spec.active_regions()}
        except Exception:
            return ""
        if not names:
            return ("The model is currently empty. Describe each new body's "
                    "shape, dimensions, parent and contents so Qwen can stage it.")
        listed = ", ".join(n + ("" if n in filled else " (empty)")
                           for n in names[:12])
        more = "" if len(names) <= 12 else f", and {len(names) - 12} more"
        return (f"Qwen can inspect and propose edits to these bodies: "
                f"{listed}{more}.")

    def _clear_example(self, _event=None):
        if self._example_showing:
            self.entry.delete("1.0", "end")
            self.entry.tag_delete("example")
            self._example_showing = False

    def _description(self):
        if self._example_showing:
            return ""
        return self.entry.get("1.0", "end").strip()

    def _read_settings(self):
        self.settings.provider = self.provider_var.get().strip() or "ollama"
        self.settings.base_url = self.url_var.get().strip()
        self.settings.model = self.model_var.get().strip()
        return self.settings

    # ==================================================================
    # Finding a model
    # ==================================================================
    def _first_look(self):
        """
        Look for a server as the window opens, quietly.

        A user who has Ollama running should not have to know that, and one who
        has nothing running should be told in a sentence what to install rather
        than left with an empty combobox.
        """
        if self.settings.model:
            self._refresh_models(quiet=True)
            return
        self._discover(quiet=True)

    # Off the window's thread, every time (F8): finding a server took 7.5 s
    # and a Test or a model list could wait out a timeout, with the window
    # frozen. Each ask gets its own copy of the settings and a number; an
    # answer to an ask that a newer one has replaced is not shown.
    def _in_background(self, work, done):
        self._net_token = getattr(self, "_net_token", 0) + 1
        token, box = self._net_token, {}

        def run():
            try:
                box["value"] = work()
            except Exception as e:
                box["error"] = e

        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        self.after(100, self._net_done, worker, box, token, done)

    def _net_done(self, worker, box, token, done):
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        if worker.is_alive():
            self.after(100, self._net_done, worker, box, token, done)
            return
        if token != self._net_token:
            return                          # replaced by a newer ask
        done(box.get("value"), box.get("error"))

    def _discover(self, quiet=False):
        self.model_status.configure(text="Looking for a local model server...")
        self._in_background(g4llm.discover,
                            lambda found, error: self._found(found or [], quiet))

    def _found(self, found, quiet):
        if not found:
            self.model_status.configure(
                text="No local model server answered. Install Ollama "
                     "(ollama.com), run 'ollama pull qwen2.5:7b-instruct', and "
                     "press Find one again. LM Studio, llama.cpp and anything "
                     "else speaking the OpenAI API on this machine work too - "
                     "type its address above.")
            return
        with_models = [f for f in found if f.models] or found
        best = with_models[0]
        self.provider_var.set(best.provider)
        self.url_var.set(best.base_url)
        self.model_box.configure(values=best.models)
        if best.models and not self.model_var.get():
            self.model_var.set(_prefer(best.models))
        self.model_status.configure(
            text="Found " + "; ".join(f.describe() for f in found))
        if not quiet:
            self._save()

    def _refresh_models(self, quiet=False):
        settings = self._read_settings().copy()

        def done(names, error):
            if error is not None:
                if not quiet:
                    self.model_status.configure(text=str(error))
                else:
                    self._discover(quiet=True)
                return
            self.model_box.configure(values=names)
            if names and not self.model_var.get():
                self.model_var.set(_prefer(names))
            self.model_status.configure(
                text=f"{len(names)} model(s) on {settings.base_url}.")

        self._in_background(lambda: g4llm.Client(settings).models(), done)

    def _test(self):
        settings = self._read_settings().copy()
        self.model_status.configure(text=f"Asking {settings.base_url}...")

        def done(result, error):
            ok, message = result if error is None else (False, str(error))
            self.model_status.configure(text=message)
            if ok:
                self._refresh_models(quiet=True)
                self._save()

        self._in_background(lambda: g4llm.Client(settings).check(), done)

    def _save(self):
        try:
            g4llm.save_settings(self._read_settings())
        except OSError:
            pass                     # a read-only folder is not worth a dialog

    # ==================================================================
    # Reading it
    # ==================================================================
    def _start(self):
        description = self._description()
        if not description:
            messagebox.showerror(
                "Nothing to read",
                "Describe what you are working on first - a paragraph is "
                "plenty. What it is, what it is made of, what is happening to "
                "it, and what you want to know.", parent=self)
            return
        settings = self._read_settings()
        if not settings.model:
            messagebox.showerror(
                "No model chosen",
                "Choose a model first. Press 'Find one' to look for a server "
                "running on this machine.", parent=self)
            return
        self._save()

        self.draft = None
        self._cancelled = False
        self.apply_button.state(["disabled"])
        self.read_button.pack_forget()
        self.stop_button.pack(side="right", padx=(0, 8))
        self.progress.pack(side="left")
        self.progress.start(12)
        self._clear_output()
        self.preview_title.set("Current model")
        self.model_preview.show(self.spec.config)
        self._say(f"Reading it with {settings.model}. Several focused passes; "
                  f"a complex model may need more than three.", "dim")

        planner = g4autofill.Planner(
            g4llm.Client(settings), self.spec,
            log=lambda line: self._queue.put(("log", line)),
            cancel=lambda: self._cancelled,
            # what the draft is previewed on is what Apply changes (F4)
            study=self.study)
        self._thread = threading.Thread(
            target=self._work, args=(planner, description), daemon=True)
        self._thread.start()
        self.after(100, self._poll)

    def _work(self, planner, description):
        try:
            self._queue.put(("done", planner.run(description)))
        except g4llm.Cancelled:
            self._queue.put(("stopped", None))
        except (g4autofill.AutofillError, g4llm.LLMError) as e:
            self._queue.put(("failed", str(e)))
        except Exception as e:
            self._queue.put(("failed", f"{type(e).__name__}: {e}"))

    def _poll(self):
        try:
            while True:
                kind, payload = self._queue.get_nowait()
                if kind == "log":
                    self._say("  " + str(payload), "dim")
                elif kind == "done":
                    self._finished(payload)
                    return
                elif kind == "stopped":
                    self._say("\nStopped.", "warn")
                    self._idle()
                    return
                elif kind == "failed":
                    self._say("\n" + str(payload), "bad")
                    self._say("Nothing has been changed.", "dim")
                    self._idle()
                    return
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _finished(self, draft):
        self.draft = draft
        self._idle()
        self._clear_output()
        if draft.model and draft.model.preview_spec is not None:
            self.model_preview.show(draft.model.preview_spec.config)
            self.preview_title.set(
                "Proposed model - not applied" if draft.model.changed()
                else "Current model - no model changes proposed")
        if draft.is_empty():
            self._say("The model read it but produced nothing usable. Try "
                      "saying it more concretely - name the parts, the "
                      "materials and what you want to know - or try a larger "
                      "model.", "bad")
            for line in draft.repairs:
                self._say("  " + line, "dim")
            return
        for heading, lines in draft.describe():
            if heading == g4autofill.DRAFT_BANNER[0]:
                # describe() opens with it on every draft; it keeps its look
                self._say(heading, "draft")
                for line in lines:
                    self._say("   " + line, "draft_line")
                continue
            self._say(heading, "head")
            tag = {"Corrected or dropped": "warn",
                   "Needs your attention": "bad",
                   "Worth knowing": "dim"}.get(heading, "body")
            for line in lines:
                self._say("   " + line, tag)
        if draft.warnings:
            self._say("\nThe red items need a decision in the interview. "
                      "Applying the proposal does not make them true.", "bad")
        self._say("\nNothing above has changed yet. Read the operations and "
                  "the proposed model, then press Apply proposal. You can edit "
                  "the result in the normal Geometry and interview pages.", "dim")
        self.apply_button.state(["!disabled"])

    def _idle(self):
        self.progress.stop()
        self.progress.pack_forget()
        self.stop_button.pack_forget()
        self.read_button.pack(side="right", padx=(0, 8))

    def _cancel(self):
        self._cancelled = True
        self._say("Stopping after this pass...", "warn")

    # ==================================================================
    # Applying it
    # ==================================================================
    def _apply(self):
        if self.draft is None:
            return
        try:
            done = g4autofill.apply(self.draft, self.study, spec=self.spec)
        except Exception as e:
            messagebox.showerror(
                "Applying proposal",
                f"Nothing was changed: {type(e).__name__}: {e}", parent=self)
            return
        self.applied = True
        self._say("\n" + "\n".join(done), "ok")
        self.apply_button.state(["disabled"])
        self.destroy()

    def _close(self):
        self._cancelled = True
        self.destroy()

    # ==================================================================
    def _clear_output(self):
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        self.out.configure(state="disabled")

    def _say(self, text, tag="body"):
        self.out.configure(state="normal")
        self.out.insert("end", text + "\n", tag)
        self.out.see("end")
        self.out.configure(state="disabled")


def _prefer(names):
    """
    Which of the installed models to offer first.

    Instruction-tuned models follow "answer with JSON and nothing else"; base
    and embedding models do not, and picking one of those by accident makes the
    whole feature look broken. So a name that says `instruct` wins, an embedding
    model never does, and the tie is broken by whatever is listed first.
    """
    def rank(name):
        lowered = name.lower()
        if "embed" in lowered or "bge" in lowered or "minilm" in lowered:
            return 3
        if "instruct" in lowered or "-it" in lowered or "chat" in lowered:
            return 0
        if "coder" in lowered or "code" in lowered:
            return 2
        return 1
    return sorted(names, key=lambda n: (rank(n), names.index(n)))[0]
