import Button from "./Button";

export default function ErrorState({
  title = "Something went wrong.",
  description = "Try again, or come back in a moment.",
  onRetry,
}) {
  return (
    <div className="border border-dashed border-line py-16 px-6 text-center">
      <p className="text-clay">{title}</p>
      <p className="text-sm text-ink/40 mt-1">{description}</p>
      {onRetry && (
        <div className="mt-4">
          <Button variant="secondary" size="compact" onClick={onRetry}>
            Try Again
          </Button>
        </div>
      )}
    </div>
  );
}
