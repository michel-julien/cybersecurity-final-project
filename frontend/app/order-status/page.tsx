import type { Metadata } from "next";
import OrderStatusPage from "@/app/components/order-status-page";

export const metadata: Metadata = {
  title: "Order status",
};

export default function OrderStatusRoute() {
  return <OrderStatusPage />;
}
