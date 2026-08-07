export function formatCurrency(amount) {
  if (amount === null || amount === undefined || amount === "") return "—";
  return `Rs ${Number(amount).toLocaleString()}`;
}
