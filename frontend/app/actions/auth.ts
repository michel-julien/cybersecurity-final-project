"use server";

import { clearCustomerSession, setCustomerSession, verifyCredentials } from "@/app/lib/auth-session";

export async function authenticateCustomer(email: string, password: string) {
  const user = await verifyCredentials(email, password);
  if (!user) {
    return { success: false as const, message: "The email or password does not match a customer account." };
  }

  let response: Response;
  try {
    const secureApiUrl = process.env.SECURE_API_URL ?? "http://127.0.0.1:5002";
    response = await fetch(`${secureApiUrl}/api/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
      cache: "no-store",
    });
  } catch {
    return { success: false as const, message: "The secure backend is unavailable. Start the Docker services and try again." };
  }

  if (!response.ok) {
    return { success: false as const, message: "The secure backend rejected this demo account." };
  }
  const payload: unknown = await response.json();
  if (typeof payload !== "object" || payload === null) {
    return { success: false as const, message: "The secure backend returned an invalid login response." };
  }
  const token = (payload as Record<string, unknown>).access_token;
  const customer = (payload as Record<string, unknown>).customer;
  const backendCustomerId = typeof customer === "object" && customer !== null
    ? (customer as Record<string, unknown>).customer_id
    : null;
  if (typeof token !== "string" || backendCustomerId !== user.customerId) {
    return { success: false as const, message: "The secure backend returned an invalid login response." };
  }

  await setCustomerSession(user.customerId, token);
  return { success: true as const, user };
}

export async function logoutCustomer() {
  await clearCustomerSession();
}
