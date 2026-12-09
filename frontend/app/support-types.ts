export type SupportMessage = {
  id: string;
  role: "user" | "support";
  content: string;
  backend?: "secure" | "vulnerable";
};

export type SupportBackend = "secure" | "vulnerable";

export type SupportResult =
  | { success: true; reply: SupportMessage }
  | { success: false; message: string };
