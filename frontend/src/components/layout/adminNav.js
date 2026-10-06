// Sidebar for every admin page — one list, so a new admin screen shows up
// everywhere at once.
export const ADMIN_NAV = [
  { to: "/dashboard/admin", label: "Overview" },
  { to: "/dashboard/admin/verification", label: "Verification Requests" },
  { to: "/dashboard/admin/users", label: "Users" },
  { to: "/dashboard/admin/reports", label: "Reports" },
  { to: "/dashboard/admin/fraud", label: "Fraud Alerts" },
  { to: "/dashboard/admin/payments", label: "Payments & Payouts" },
  { to: "/dashboard/admin/audit", label: "Audit Log" },
];
