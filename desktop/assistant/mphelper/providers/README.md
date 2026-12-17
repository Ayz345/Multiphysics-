# Providers

A provider takes one step of the loop: `Provider.step(view) -> Step(text, tool_calls, stop)` (`base.py`).
The loop gives it a `View`: `system` (the rules, `rules.system_text`), `tools` (the service's
`assistant.tools` with `quotes` added to every edit, plus `ask_person` and `redirect`), `messages` (the
person's words, the provider's earlier steps, each tool's result), `language`, `digests`.

Here today, no model anywhere:
- `perfect` / `careless` (`scripted.py`, `translate.py`): play a direction of the evaluation set; `careless`
  tries every trap so the locks can be measured.
- `replay` (`replay.py`): plays recorded steps from a JSON file (tests; later a real model's transcript).

## Real providers

**Owner's decision (2 Dec):** the app offers BOTH real paths as the person's own choice in settings: the
**Claude API** and a **local model (Ollama)**. Neither is on until the person picks one. Nothing in this job
talks to either: this section says what each must implement against `Provider`, so it can be added later as one
file in this folder without touching the loop, the wire or the host.

### What every real provider must do

1. **Map the View to the model's request** each step: `system` as the system instructions; `tools` as tool
   definitions with their `input_schema` given **as is** (strict: `additionalProperties: false`, `required`,
   enums from the open study; never hand-written, never loosened); `messages` in order (person → assistant
   steps with their tool calls → one tool result per call, matched by `id`).
2. **Return a `Step`**: `tool_calls` as `ToolCall(id, name, input)` with the provider's own call ids (the loop
   echoes them back as `messages[].id`); `text` may be kept but is never shown (the loop drops it);
   `stop=True` when the model ends its turn.
3. **Validate before returning**: every call's `input` against its tool's schema; a call that does not
   validate is not passed on as is: the provider answers it itself as a tool result
   `{"ok": false, "refused": {"code": "provider.schema", "text": <which key>}}` on the next step, so the model
   corrects it or asks (same path as any refusal).
4. **Refusals come back as tool results**, never as errors: `content = {"ok": false, "refused": {code, text,
   field?, candidates?}}`. Send that to the model as the tool's result (the API's `is_error` may be set) and do
   not retry for it: the loop blocks a resent guess and asks the person after `--refusal-limit`.
5. **No state outside the turn** beyond what `View.messages` holds; `reset()` drops it. Conversation stays in
   memory only: no file, no log of prompts or answers, no words in exceptions (the loop reports
   only an exception's type).
6. **Keys and endpoints come from the host**, never from a file in the repository, a study or the log: the
   shell reads the key from the Windows Credential Manager and passes it to the helper at start (environment
   of the child process only). The model id is read from settings, not hard-coded.
7. **Timeouts and cancel**: `step` must return within the host's timeout; a provider that streams checks
   between chunks whether the loop asked it to stop (the loop polls `turn.cancel` between steps).

### Claude API (`providers/claude.py`: built 2 Dec, never yet run against the API)

- The official SDK (`anthropic`), imported only when this provider is made; the rest of the helper stays
  standard library. The key is this process's `ANTHROPIC_API_KEY` (the shell sets it from the Credential
  Manager for this path only); the model's name is `--model`, from settings.
- One request per step, streamed and read whole (`messages.stream(...).get_final_message()`): `system` (one
  cached block), `tools` (each `name`, `description`, `input_schema` as is, `eager_input_streaming`), adaptive
  thinking, the turn as `messages`. A tool's dot is sent as `__` (`part.add` → `part__add`) and mapped back.
- The first user message holds the four cards' digests, then the person's words.
- The answer's blocks go back **as they came** (thinking blocks included); every `tool_use` gets one
  `tool_result` with the same id: the host's digest or refusal (`is_error` on a refusal), or this provider's own
  `provider.schema` / `provider.tool.unknown` for a call it did not pass on (`mphelper/schema.py`).
- A cut-off answer with a tool call in it is never run (`StepCutOff`); a declined request is `ModelDeclined`;
  three steps of nothing but broken calls is `NoValidCall`. The loop reports only these type names.
- `tests/test_claude.py` plays all of this against a made-up client. What only a real run can show (the SDK's
  own shapes, strict tool use, the cache actually hitting) is **not checked**.
- The study's content and the person's words leave the machine on this path: the panel says so before the
  first turn; this provider never runs unless the person picked it.

### Local model through Ollama (`providers/ollama.py`: built 2 Dec)

- Plain `http.client` to 127.0.0.1 / ::1 only (no
  proxy, no redirect followed, no auth header); `/api/show` first, and a relayed model (`remote_host`,
  `remote_model`, a "cloud" name) is refused; mode `tools` when the model can call tools, else the `envelope`
  below; every step sends `num_ctx` 16384 and temperature 0 (and `think: false` for a thinking model); a prompt
  that fills the window is `ContextFull`, never used. `tests/test_ollama.py` (no model). `tools/run_eval.py
  --provider local --model <name>` runs the set against a real local model.
- Nothing leaves the machine; the endpoint is local only and the provider refuses any other host
  (the core's `g4llm` rule).
- **A model with native tool calls**: the same mapping as above through its chat endpoint's `tools`.
- **A model without native tool calls** must take a **constrained JSON step**: the provider asks for exactly
  one object per step, `{"calls": [{"name": <tool>, "input": {...}}], "stop": bool}`, with the request's JSON
  format constrained to that envelope (Ollama's `format` with a JSON schema whose `name` is the enum of tool
  names); it then validates each `input` against **the same tool schema** from `View.tools` (rule 3 above) and
  turns a failure into a `provider.schema` refusal fed back on the next step, never into a guessed repair.
- Smaller local models are expected to ask more and do less: keep `--max-steps` and
  `--refusal-limit` as they are; do not loosen a schema to make a small model pass.
- No tool loop with a local model has been measured here: run `tools/run_eval.py` with it before
  anyone calls it working.
