"use server";

import { clearCustomerSession, setCustomerSession, verifyCredentials } from "@/app/lib/auth-session";

export async function authenticateCustomer(email: string, password: string) {
  const user = await verifyCredentials(email, password);
  if (!user) {
    return { success: false as const, message: "The email or password does not match a customer account." };
  }
  await setCustomerSession(user.customerId);
  return { success: true as const, user };
}

export async function logoutCustomer() {
  await clearCustomerSession();
}
