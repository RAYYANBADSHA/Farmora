import { useId } from "react";

/**
 * FormField — a real <label> associated to its input (fixes a real
 * accessibility gap: the old forms used placeholder text as the only label),
 * plus a field-level error slot per design system §11.
 *
 * Renders a plain <input> by default; pass `as="textarea"` or `as="select"`
 * for those cases (children become <option>s for select).
 */
export default function FormField({
  label,
  error,
  as = "input",
  hint,
  className = "",
  children,
  ...inputProps
}) {
  const id = useId();
  const errorId = error ? `${id}-error` : undefined;

  const fieldClass = `w-full border bg-paper px-3 py-2 focus:outline-none transition-colors ${
    error ? "border-clay" : "border-line focus:border-ink"
  } ${className}`;

  return (
    <div>
      <label htmlFor={id} className="block text-xs font-mono uppercase tracking-wide text-ink/60 mb-1">
        {label}
      </label>

      {as === "textarea" ? (
        <textarea id={id} className={fieldClass} aria-invalid={!!error} aria-describedby={errorId} {...inputProps} />
      ) : as === "select" ? (
        <select id={id} className={fieldClass} aria-invalid={!!error} aria-describedby={errorId} {...inputProps}>
          {children}
        </select>
      ) : (
        <input id={id} className={fieldClass} aria-invalid={!!error} aria-describedby={errorId} {...inputProps} />
      )}

      {error && (
        <p id={errorId} className="text-clay text-xs mt-1">
          {error}
        </p>
      )}
      {!error && hint && <p className="text-ink/40 text-xs mt-1">{hint}</p>}
    </div>
  );
}
