export const orderStatuses = [
  "at_warehouse",
  "out_for_delivery",
  "delivered",
] as const;

export type OrderStatus = (typeof orderStatuses)[number];

export type OrderItem = {
  name: string;
  quantity: number;
};

export type CustomerOrder = {
  id: string;
  customerId: string;
  status: OrderStatus;
  deliveryAddress: string;
  total: number;
  currency: string;
  items: OrderItem[];
};

export type OrderResult =
  | { success: true; order: CustomerOrder }
  | { success: false; message: string };
