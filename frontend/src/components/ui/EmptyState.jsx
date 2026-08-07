export default function EmptyState({ title, description, action }) {
  return (
    <div className="border border-dashed border-line py-16 px-6 text-center">
      <p className="text-ink/60">{title}</p>
      {description && <p className="text-sm text-ink/40 mt-1">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
