/** Account password rules. The backend (schemas/auth.py) enforces the same ones. */
export const PASSWORD_RULES: { label: string; test: (pw: string) => boolean }[] = [
  { label: "At least 6 characters", test: (pw) => pw.length >= 6 },
  { label: "A letter", test: (pw) => /\p{L}/u.test(pw) },
  { label: "A number", test: (pw) => /\p{N}/u.test(pw) },
  { label: "A symbol, e.g. ! @ # $ %", test: (pw) => /[^\p{L}\p{N}\s]/u.test(pw) },
];

export function passwordOk(pw: string): boolean {
  return PASSWORD_RULES.every((r) => r.test(pw));
}
