"use client";
import { useMutation } from "@tanstack/react-query";
import { CopyLink, Sheet, type EmailStatus } from "@/components/records/form";
import { api } from "@/lib/api";

/** token is null when the link isn't for the admin's eyes: the account also opens something beyond their client. */
type Sent = { email: string; expires_at: string; token: string | null; email_status: EmailStatus };

/** An admin sends someone a one-time link to choose a new password. */
export function ResetPasswordSheet({ path, name, email, onClose }: { path: string; name: string; email: string; onClose: () => void }) {
  const send = useMutation({ mutationFn: () => api<Sent>(path, { method: "POST" }) });
  const sent = send.data;
  if (sent) {
    const emailed = sent.email_status === "sent";
    return (
      <Sheet open title={emailed ? "Link sent" : sent.token ? "Link ready" : "The email wasn't sent"} sub={`For ${name}.`} onClose={onClose} onSubmit={onClose} submitLabel="Done">
        <div className="space-y-3 sm:col-span-2">
          <p role="status" className={`text-[13px] ${emailed ? "text-ops-ink2" : "text-ops-amber"}`}>
            {emailed
              ? `We emailed the link to ${sent.email}. It works once, for 24 hours.${sent.token ? " If it doesn't arrive, ask them to check spam, or send it yourself." : ""}`
              : sent.token
                ? `We couldn't email ${sent.email}. Send them this link yourself, by WhatsApp or SMS. It works once, for 24 hours.`
                : `We couldn't email ${sent.email}, and for security the link can't be shown here. Try again in a few minutes.`}
          </p>
          {sent.token && (
            <>
              <CopyLink link={`${window.location.origin}/reset-password/${sent.token}`} label="Password link" />
              <p className="text-[12px] text-ops-muted">Send it only to {name}: whoever opens it can use their account. It&apos;s only shown now.</p>
            </>
          )}
        </div>
      </Sheet>
    );
  }
  return (
    <Sheet
      open
      title={`Reset ${name}'s password`}
      sub={`We'll email ${email} a link to choose a new password.`}
      onClose={onClose}
      onSubmit={() => send.mutate()}
      submitLabel="Send link"
      busy={send.isPending}
      error={send.error?.message}
    >
      <p className="text-[13px] text-ops-muted sm:col-span-2">Their current password keeps working until they use the link. Then it stops, and they&apos;re signed out everywhere else.</p>
    </Sheet>
  );
}
