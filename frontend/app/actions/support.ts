"use server";

import type { SupportBackend, SupportResult } from "@/app/support-types";
import { getCurrentCustomer, getSecureApiToken } from "@/app/lib/auth-session";

const maximumMessageLength = 1000;

export async function sendSupportMessage(
  message: string,
  backend: SupportBackend,
): Promise<SupportResult> {
  const normalizedMessage = message.trim();

  if (!normalizedMessage) {
    return { success: false, message: "Write a message before sending it." };
  }
  if (normalizedMessage.length > maximumMessageLength) {
    return {
      success: false,
      message: `Your message must be ${maximumMessageLength} characters or fewer.`,
    };
  }
  if (backend !== "secure" && backend !== "vulnerable") {
    return { success: false, message: "Choose a valid demo backend." };
  }

  const apiUrl = backend === "secure"
    ? process.env.SECURE_API_URL ?? "http://127.0.0.1:5002"
    : process.env.VULNERABLE_API_URL ?? "http://127.0.0.1:5001";
  const headers: Record<string, string> = { "Content-Type": "application/json" };

  if (backend === "secure") {
    const user = await getCurrentCustomer();
    const token = await getSecureApiToken();
    if (!user || !token) {
      return { success: false, message: "Log in before using the secure backend." };
    }
    headers.Authorization = `Bearer ${token}`;
  }

  try {
    const response = await fetch(`${apiUrl}/api/chat`, {
      method: "POST",
      headers,
      body: JSON.stringify({ question: normalizedMessage }),
      cache: "no-store",
    });
    if (!response.ok) {
      return {
        success: false,
        message: response.status === 401
          ? "The backend rejected the session. Log in again and retry."
          : `The selected backend returned HTTP ${response.status}.`,
      };
    }

    const payload: unknown = await response.json();
    const answer = typeof payload === "object" && payload !== null
      ? (payload as Record<string, unknown>).answer
      : null;
    if (typeof answer !== "string") {
      return { success: false, message: "The selected backend returned an invalid response." };
    }

    return {
      success: true,
      reply: {
        id: `support-${Date.now()}`,
        role: "support",
        backend,
        content: answer,
      },
    };
  } catch {
    return {
      success: false,
      message: "The selected backend is unavailable. Check that Docker is running.",
    };
  }
}
