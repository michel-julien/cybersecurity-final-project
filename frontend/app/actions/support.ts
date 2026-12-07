"use server";

import type { SupportResult } from "@/app/support-types";
import { getCurrentCustomer } from "@/app/lib/auth-session";

const maximumMessageLength = 1000;

function createSupportReply(message: string, customerId?: string) {
  const normalizedMessage = message.toLowerCase();
  const customerReference = customerId
    ? ` Your customer reference is ${customerId}.`
    : "";

  if (
    normalizedMessage.includes("status") ||
    normalizedMessage.includes("track") ||
    normalizedMessage.includes("where") ||
    normalizedMessage.includes("delivery")
  ) {
    return `Thanks for your delivery question.${customerReference} The support backend has received your message and will review the latest order information.`;
  }

  if (
    normalizedMessage.includes("address") ||
    normalizedMessage.includes("change")
  ) {
    return `Thanks for letting us know.${customerReference} The support backend has received your request and will check whether the delivery details can still be updated.`;
  }

  return `Thanks for contacting PeperoLife.${customerReference} The support backend has received your message. Our team will review it and reply with more information soon.`;
}

export async function sendSupportMessage(
  message: string,
): Promise<SupportResult> {
  const normalizedMessage = message.trim();

  if (!normalizedMessage) {
    return {
      success: false,
      message: "Write a message before sending it.",
    };
  }

  if (normalizedMessage.length > maximumMessageLength) {
    return {
      success: false,
      message: `Your message must be ${maximumMessageLength} characters or fewer.`,
    };
  }

  const user = await getCurrentCustomer();

  return {
    success: true,
    reply: {
      id: `support-${Date.now()}`,
      role: "support",
      content: createSupportReply(normalizedMessage, user?.customerId),
    },
  };
}
