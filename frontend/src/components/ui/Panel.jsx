/** Panel — a bordered surface for a single focused task (forms). See design system §12 for the distinction vs. LedgerRow. */
export default function Panel({ children, className = "" }) {
  return <div className={`border border-line bg-paper-raised p-8 ${className}`}>{children}</div>;
}
