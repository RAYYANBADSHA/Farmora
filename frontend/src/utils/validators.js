/**
 * Browser-side copies of the backend rules in users/validators.py, so most
 * mistakes are caught while typing. The server still checks everything;
 * these return an error message, or null when the value is fine.
 */

const letters = (value) => [...value].filter((c) => /\p{L}/u.test(c)).length;

export function checkPersonName(value) {
  const name = value.trim().replace(/\s+/g, " ");
  if (letters(name) < 2) return "Enter your name (at least 2 letters).";
  if (!/^[\p{L} .'-]+$/u.test(name)) return "Name can only contain letters, spaces, dots, hyphens and apostrophes.";
  return null;
}

export function checkDisplayName(value) {
  const name = value.trim();
  if (!name) return null;
  if (letters(name) < 2) return "Display name needs at least 2 letters.";
  if (!/^[\p{L}\p{N} .'&-]+$/u.test(name)) return "Display name can only contain letters, numbers, spaces and . ' - &";
  return null;
}

export function checkPkPhone(value) {
  const digits = value.trim().replace(/[\s\-()]/g, "");
  if (!digits) return null;
  if (/^(\+92|0092|92|0)3\d{9}$/.test(digits)) return null;
  return "Enter a valid Pakistani mobile number, e.g. 03001234567.";
}

export function checkCnic(value) {
  const digits = value.trim().replace(/[\s-]/g, "");
  if (!digits) return null;
  return /^\d{13}$/.test(digits) ? null : "CNIC must be 13 digits, e.g. 35202-1234567-1.";
}

export function checkPassword(value) {
  if (value.length < 8) return "Use at least 8 characters.";
  if (/^\d+$/.test(value)) return "Password can't be only numbers.";
  return null;
}

export function checkText(value, label, { min = 2, max = 255, required = true } = {}) {
  const text = value.trim();
  if (!text) return required ? `${label} is required.` : null;
  if (text.length < min || letters(text) === 0) return `Enter a real ${label.toLowerCase()}.`;
  if (text.length > max) return `${label} must be ${max} characters or less.`;
  return null;
}

/** Runs { field: () => message|null } checks; returns only the failures. */
export function collectErrors(checks) {
  return Object.fromEntries(
    Object.entries(checks)
      .map(([field, check]) => [field, check()])
      .filter(([, message]) => message),
  );
}
