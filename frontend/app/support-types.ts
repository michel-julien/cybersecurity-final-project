export type SupportMessage = {
  id: string;
  role: "user" | "support";
  content: string;
};

export type SupportResult =
  | { success: true; reply: SupportMessage }
  | { success: false; message: string };
