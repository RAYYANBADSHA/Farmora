export function formatCurrency(amount) {
  if (amount === null || amount === undefined || amount === "") return "—";
  return `PKR ${Number(amount).toLocaleString()}`;
}
