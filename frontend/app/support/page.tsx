import type { Metadata } from "next";
import SupportChat from "@/app/components/support-chat";

export const metadata: Metadata = {
  title: "Support",
};

export default function SupportPage() {
  return <SupportChat />;
}
