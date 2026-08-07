const VARIANTS = {
  primary: "bg-ink text-paper hover:bg-forest",
  secondary: "border border-ink text-ink hover:bg-forest-light",
  ghost: "text-ink hover:text-forest hover:underline bg-transparent",
  destructive: "bg-clay text-paper hover:bg-clay/90",
};

const SIZES = {
  default: "px-5 py-2.5 text-sm",
  compact: "px-3 py-1.5 text-xs",
};

/**
 * Button — the only button styling in the app should come from here.
 * variant: primary | secondary | ghost | destructive
 * size: default | compact
 */
export default function Button({
  variant = "primary",
  size = "default",
  isLoading = false,
  disabled = false,
  className = "",
  children,
  ...props
}) {
  return (
    <button
      disabled={disabled || isLoading}
      className={`font-medium transition disabled:opacity-50 disabled:cursor-not-allowed focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink ${VARIANTS[variant]} ${SIZES[size]} ${className}`}
      {...props}
    >
      {isLoading ? "…" : children}
    </button>
  );
}
