"use server";

import { readFile } from "node:fs/promises";
import path from "node:path";
import { getCurrentCustomer } from "@/app/lib/auth-session";
import {
  orderStatuses,
  type OrderItem,
  type OrderResult,
  type OrderStatus,
} from "@/app/order-types";

type RawOrder = {
  id: string;
  customer_id: string;
  status: OrderStatus;
  delivery_address: string;
  total: number;
  currency: string;
  items: OrderItem[];
};

const ordersPath = path.join(process.cwd(), "..", "db", "orders.json");

function isOrderStatus(value: unknown): value is OrderStatus {
  return (
    typeof value === "string" &&
    orderStatuses.includes(value as OrderStatus)
  );
}

function isOrderItem(value: unknown): value is OrderItem {
  if (typeof value !== "object" || value === null) {
    return false;
  }

  const record = value as Record<string, unknown>;

  return (
    typeof record.name === "string" &&
    typeof record.quantity === "number"
  );
}

function isRawOrder(value: unknown): value is RawOrder {
  if (typeof value !== "object" || value === null) {
    return false;
  }

  const record = value as Record<string, unknown>;

  return (
    typeof record.id === "string" &&
    typeof record.customer_id === "string" &&
    isOrderStatus(record.status) &&
    typeof record.delivery_address === "string" &&
    typeof record.total === "number" &&
    typeof record.currency === "string" &&
    Array.isArray(record.items) &&
    record.items.every(isOrderItem)
  );
}

async function readOrders() {
  const file = await readFile(ordersPath, "utf8");
  const parsed: unknown = JSON.parse(file);

  if (typeof parsed !== "object" || parsed === null) {
    throw new Error("The order database must contain an object.");
  }

  return Object.entries(parsed).filter(
    (entry): entry is [string, RawOrder] => isRawOrder(entry[1]),
  );
}

export async function getCustomerOrder(): Promise<OrderResult> {
  const user = await getCurrentCustomer();
  if (!user) {
    return { success: false, message: "Please log in to view your delivery." };
  }
  const customerId = user.customerId;
  const orderEntry = (await readOrders()).find(
    ([, order]) => order.customer_id === customerId,
  );

  if (!orderEntry) {
    return {
      success: false,
      message: "No delivery is assigned to this customer yet.",
    };
  }

  const [, order] = orderEntry;

  return {
    success: true,
    order: {
      id: order.id,
      customerId: order.customer_id,
      status: order.status,
      deliveryAddress: order.delivery_address,
      total: order.total,
      currency: order.currency,
      items: order.items,
    },
  };
}
