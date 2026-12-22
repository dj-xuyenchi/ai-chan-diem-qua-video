import type { UserRecord } from "../domain/User";

export function generateStudentEmail(fullName: string, users: UserRecord[]) {
  const nameParts = fullName
    .trim()
    .split(/\s+/)
    .map((part) => part
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[đĐ]/g, "d")
      .toLocaleLowerCase("vi")
      .replace(/[^a-z0-9]/g, ""))
    .filter(Boolean);
  const givenName = nameParts.pop();
  if (!givenName) return "";

  const initials = nameParts.map((part) => part[0]).join("");
  const emailPrefix = `${givenName}${initials ? `.${initials}` : ""}`.slice(0, 55);
  const existingEmails = new Set(users.map((user) => user.email.toLocaleLowerCase("en-US")));
  let suffix = 1;
  let email = `${emailPrefix}${suffix}@hau.com.vn`;
  while (existingEmails.has(email.toLocaleLowerCase("en-US"))) {
    suffix += 1;
    email = `${emailPrefix}${suffix}@hau.com.vn`;
  }
  return email;
}
