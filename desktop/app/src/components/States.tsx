import { Button } from "./Button";

/** Loading: a quiet line that fills, never a spinner wall. */
export function LoadingState({ label }: { label: string }) {
  return (
    <div className="state state-loading" role="status" aria-live="polite">
      <span className="state-line" aria-hidden="true" />
      <span className="state-label">{label}</span>
    </div>
  );
}

/** Error: what happened and the way out. Errors do not apologise. */
export function ErrorState({ title, body, detail, retryLabel, onRetry }: { title: string; body?: string; detail?: string; retryLabel: string; onRetry?: () => void }) {
  return (
    <div className="state state-error" role="alert">
      <span className="state-mark" aria-hidden="true" />
      <div className="state-text">
        <p className="state-title">{title}</p>
        {body ? <p className="state-body">{body}</p> : null}
        {detail ? <p className="state-detail num">{detail}</p> : null}
      </div>
      {onRetry ? (
        <Button variant="secondary" onClick={onRetry}>
          {retryLabel}
        </Button>
      ) : null}
    </div>
  );
}

/** Empty: an invitation to act, one sentence. */
export function EmptyState({ text }: { text: string }) {
  return <p className="state state-empty">{text}</p>;
}
