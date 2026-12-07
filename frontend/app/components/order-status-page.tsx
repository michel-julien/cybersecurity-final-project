"use client";

import Link from "next/link";
import {
  AlertCircle,
  ArrowUpRight,
  CheckCircle2,
  LifeBuoy,
  LoaderCircle,
  MapPin,
  Truck,
  Warehouse,
} from "lucide-react";
import { useEffect, useState } from "react";
import { getCustomerOrder } from "@/app/actions/orders";
import { useAuth } from "@/app/components/auth-provider";
import {
  orderStatuses,
  type CustomerOrder,
  type OrderStatus,
} from "@/app/order-types";
import { buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

const timelineSteps: Array<{
  status: OrderStatus;
  label: string;
  description: string;
}> = [
  {
    status: "at_warehouse",
    label: "At warehouse",
    description: "Your Pepero box is packed and waiting to leave.",
  },
  {
    status: "out_for_delivery",
    label: "Out for delivery",
    description: "Your delivery partner is bringing it to your address.",
  },
  {
    status: "delivered",
    label: "Delivered",
    description: "Your sweet surprise has arrived safely.",
  },
];

function statusLabel(status: OrderStatus) {
  return timelineSteps.find((step) => step.status === status)?.label ?? status;
}

function StatusIcon({ status }: { status: OrderStatus }) {
  if (status === "at_warehouse") {
    return <Warehouse aria-hidden="true" />;
  }

  if (status === "out_for_delivery") {
    return <Truck aria-hidden="true" />;
  }

  return <CheckCircle2 aria-hidden="true" />;
}

function formatTotal(order: CustomerOrder) {
  return new Intl.NumberFormat("en-KR", {
    style: "currency",
    currency: order.currency,
    maximumFractionDigits: 0,
  }).format(order.total);
}

export default function OrderStatusPage() {
  const { user } = useAuth();
  const [order, setOrder] = useState<CustomerOrder | null>(null);
  const [error, setError] = useState("");
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    if (!user) {
      return;
    }

    let isCancelled = false;

    async function loadOrder() {
      setIsLoading(true);
      setError("");

      try {
        const result = await getCustomerOrder();

        if (isCancelled) {
          return;
        }

        if (!result.success) {
          setOrder(null);
          setError(result.message);
          return;
        }

        setOrder(result.order);
      } catch {
        if (!isCancelled) {
          setOrder(null);
          setError("We could not load this delivery right now.");
        }
      } finally {
        if (!isCancelled) {
          setIsLoading(false);
        }
      }
    }

    void loadOrder();

    return () => {
      isCancelled = true;
    };
  }, [user]);

  if (!user) {
    return (
      <section className="order-status-page">
        <Card className="order-empty-card">
          <CardHeader>
            <p className="eyebrow">Delivery tracking</p>
            <CardTitle>Log in to see your delivery.</CardTitle>
            <CardDescription>
              Your order timeline and delivery address will appear here after
              you log in.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Link
              className={buttonVariants({ className: "button button-primary" })}
              href="/login"
            >
              Log in <ArrowUpRight aria-hidden="true" />
            </Link>
          </CardContent>
        </Card>
      </section>
    );
  }

  if (isLoading) {
    return (
      <section className="order-status-page">
        <div className="order-loading" aria-live="polite">
          <LoaderCircle aria-hidden="true" className="animate-spin" />
          Loading your delivery...
        </div>
      </section>
    );
  }

  if (error || !order) {
    return (
      <section className="order-status-page">
        <Card className="order-empty-card">
          <CardHeader>
            <AlertCircle aria-hidden="true" className="order-error-icon" />
            <CardTitle>Delivery unavailable</CardTitle>
            <CardDescription>{error}</CardDescription>
          </CardHeader>
          <CardContent>
            <Link
              className={buttonVariants({ className: "button button-primary" })}
              href="/"
            >
              Back home <ArrowUpRight aria-hidden="true" />
            </Link>
          </CardContent>
        </Card>
      </section>
    );
  }

  const currentStatusIndex = orderStatuses.indexOf(order.status);

  return (
    <section className="order-status-page">
      <div className="page-container order-status-shell">
        <div className="order-status-heading">
          <div>
            <p className="eyebrow">
              <span className="eyebrow-dot" aria-hidden="true" />
              Delivery tracking
            </p>
            <h1>Hi {user.name}, here&apos;s your sweet delivery.</h1>
            <p>
              Follow order <strong>{order.id}</strong> from our warehouse to
              your doorstep.
            </p>
          </div>
          <div className="delivery-address">
            <MapPin aria-hidden="true" />
            <div>
              <span>Delivering to</span>
              <strong>{order.deliveryAddress}</strong>
            </div>
          </div>
        </div>

        <Card className="order-card">
          <CardHeader className="order-card-header">
            <div>
              <p className="eyebrow">Order {order.id}</p>
              <CardTitle>{statusLabel(order.status)}</CardTitle>
            </div>
            <span className={`order-status-pill status-${order.status}`}>
              {statusLabel(order.status)}
            </span>
          </CardHeader>

          <CardContent className="order-card-content">
            <div className="delivery-timeline" aria-label="Delivery progress">
              {timelineSteps.map((step, index) => {
                const stepState =
                  index < currentStatusIndex
                    ? "is-complete"
                    : index === currentStatusIndex
                      ? "is-current"
                      : "is-upcoming";

                return (
                  <div className={`timeline-step ${stepState}`} key={step.status}>
                    <div className="timeline-marker">
                      <StatusIcon status={step.status} />
                    </div>
                    <div className="timeline-copy">
                      <strong>{step.label}</strong>
                      <span>{step.description}</span>
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="order-details-grid">
              <div className="order-detail-block">
                <span>Items</span>
                <ul>
                  {order.items.map((item) => (
                    <li key={item.name}>
                      {item.name} <strong>× {item.quantity}</strong>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="order-detail-block order-total-block">
                <span>Total</span>
                <strong>{formatTotal(order)}</strong>
              </div>
            </div>
          </CardContent>
        </Card>

        <div className="order-support">
          <div className="support-copy">
            <LifeBuoy aria-hidden="true" />
            <div>
              <strong>Need help with this delivery?</strong>
              <span>Our support team is here for your Pepero surprise.</span>
            </div>
          </div>
          <Link
            className={buttonVariants({
              className: "button button-light",
              variant: "secondary",
            })}
            href="/support"
          >
            Contact support <ArrowUpRight aria-hidden="true" />
          </Link>
        </div>
      </div>
    </section>
  );
}
