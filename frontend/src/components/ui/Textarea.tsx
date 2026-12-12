import { useId } from "react";

interface TextareaProps extends Omit<React.TextareaHTMLAttributes<HTMLTextAreaElement>, "className"> {
  label?: string;
  error?: string;
  /** Class applied to the wrapping div, not the <textarea> itself. */
  wrapperClassName?: string;
}

/** Input's field, several lines tall: same label, error and sizes. */
export default function Textarea({ label, error, wrapperClassName = "", id, rows = 3, ...props }: TextareaProps) {
  const generatedId = useId();
  const textareaId = id ?? generatedId;

  return (
    <div className={wrapperClassName}>
      {label && (
        <label htmlFor={textareaId} className="mb-1.5 block text-small font-semibold text-text-secondary">
          {label}
        </label>
      )}
      <textarea
        id={textareaId}
        rows={rows}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? `${textareaId}-error` : props["aria-describedby"]}
        {...props}
        className={`block w-full resize-y rounded-lg border bg-surface px-3 py-2.5 text-input text-text lg:text-body placeholder:text-text-muted transition-colors focus:outline-none focus:ring-2 ${
          error
            ? "border-danger focus:border-danger focus:ring-danger-ring"
            : "border-input-border focus:border-accent focus:ring-accent/20"
        }`}
      />
      {error && <p id={`${textareaId}-error`} className="mt-1 text-caption text-danger-text-alt">{error}</p>}
    </div>
  );
}
