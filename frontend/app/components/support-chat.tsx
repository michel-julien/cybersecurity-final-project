"use client";

import { LoaderCircle, MessageCircle, Send } from "lucide-react";
import { useState, type FormEvent } from "react";
import { sendSupportMessage } from "@/app/actions/support";
import type { SupportBackend, SupportMessage } from "@/app/support-types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

const maximumMessageLength = 1000;

export default function SupportChat() {
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState<SupportMessage[]>([
    {
      id: "welcome",
      role: "support",
      content:
        "Hi! Tell us what you need help with, and the PeperoLife support backend will respond here.",
    },
  ]);
  const [error, setError] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [backend, setBackend] = useState<SupportBackend>("secure");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const nextMessage = message.trim();

    if (!nextMessage || isSending) {
      return;
    }

    setError("");
    setMessage("");
    setMessages((currentMessages) => [
      ...currentMessages,
      {
        id: `user-${Date.now()}`,
        role: "user",
        content: nextMessage,
      },
    ]);
    setIsSending(true);

    try {
      const result = await sendSupportMessage(nextMessage, backend);

      if (!result.success) {
        setError(result.message);
        return;
      }

      setMessages((currentMessages) => [
        ...currentMessages,
        result.reply,
      ]);
    } catch {
      setError("We could not send your message. Please try again.");
    } finally {
      setIsSending(false);
    }
  }

  return (
    <section className="support-page">
      <Card className="support-card support-chat-card">
        <CardHeader className="support-chat-header">
          <p className="eyebrow">
            <MessageCircle aria-hidden="true" /> PeperoLife support
          </p>
          <CardTitle>How can we help?</CardTitle>
        </CardHeader>

        <CardContent className="support-card-content">
          <div
            aria-live="polite"
            aria-label="Support conversation"
            className="support-messages"
            role="log"
          >
            {messages.map((chatMessage) => (
              <div
                className={`support-message support-message-${chatMessage.role}`}
                key={chatMessage.id}
              >
                <span className="support-message-label">
                  {chatMessage.role === "user"
                    ? "You"
                    : `PeperoLife support${chatMessage.backend ? ` · ${chatMessage.backend}` : ""}`}
                </span>
                <p>{chatMessage.content}</p>
              </div>
            ))}
            {isSending && (
              <div className="support-message support-message-support support-message-pending">
                <span className="support-message-label">PeperoLife support</span>
                <p>
                  <LoaderCircle aria-hidden="true" className="animate-spin" />
                  Preparing a response...
                </p>
              </div>
            )}
          </div>

          <form className="support-form" onSubmit={handleSubmit}>
            <div className="support-backend-field">
              <Label htmlFor="support-backend">Demo backend</Label>
              <select
                id="support-backend"
                onChange={(event) => setBackend(event.target.value as SupportBackend)}
                value={backend}
              >
                <option value="secure">Secure</option>
                <option value="vulnerable">Vulnerable</option>
              </select>
              <p>
                Secure requires a demo login. Vulnerable is intentionally unauthenticated for the attack demonstration.
              </p>
            </div>
            <Label htmlFor="support-message">Your message</Label>
            <Textarea
              aria-describedby="support-message-help"
              disabled={isSending}
              id="support-message"
              maxLength={maximumMessageLength}
              onChange={(event) => setMessage(event.target.value)}
              placeholder="Ask us about your Pepero delivery..."
              rows={5}
              value={message}
            />
            <div className="support-form-footer">
              <span id="support-message-help">
                {message.length}/{maximumMessageLength}
              </span>
              <Button
                className="button button-primary"
                disabled={isSending || !message.trim()}
                type="submit"
              >
                {isSending ? (
                  <>
                    <LoaderCircle aria-hidden="true" className="animate-spin" />
                    Sending...
                  </>
                ) : (
                  <>
                    Send message <Send aria-hidden="true" />
                  </>
                )}
              </Button>
            </div>
            {error && (
              <p aria-live="assertive" className="support-error" role="alert">
                {error}
              </p>
            )}
          </form>
        </CardContent>
      </Card>
    </section>
  );
}
