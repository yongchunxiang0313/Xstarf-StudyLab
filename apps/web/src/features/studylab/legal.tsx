import type { ReactNode } from "react";
import { Link } from "@tanstack/react-router";
import { ScrollText } from "lucide-react";
import { AuthLayout } from "./auth";

const VERSION = "2026-11-25";

function Article({ title, children }: { title: string; children: ReactNode }) {
  return (
    <AuthLayout icon={<ScrollText size={28} />} title={title}>
      <div className="legal-copy">
        <p>Version {VERSION}. Operated by Xstarf.</p>
        {children}
        <p>
          <Link to="/">Back to StudyLab</Link>
        </p>
      </div>
    </AuthLayout>
  );
}

export function TermsPage() {
  return (
    <Article title="Terms of Service">
      <p>
        StudyLab stores the courses, materials, flashcards, and study history you add, and shows
        them only to your account. You keep responsibility for the materials you upload and for
        having the right to use them.
      </p>
      <p>
        Accounts may be created by you when registration is open, or by the server operator. You
        must give a working email address and keep your password to yourself. We may close an
        account that is unused, unverified, or used to abuse the service.
      </p>
      <p>
        The service is provided as available. Study records can be exported from Settings and from
        Account. Deleting the account removes its data from this server and cannot be undone.
      </p>
    </Article>
  );
}

export function PrivacyPage() {
  return (
    <Article title="Privacy Notice">
      <p>We store what the account needs to work:</p>
      <ul>
        <li>Name, username, email address, an optional phone number, and a hashed password.</li>
        <li>The courses, notes, files, flashcards, reviews, and quizzes you add.</li>
        <li>Sign-in sessions, security events, and the record of accepting these terms.</li>
        <li>Email delivery records. Message contents are deleted after delivery.</li>
      </ul>
      <p>
        Passwords and session tokens are stored only as one-way hashes. Phone numbers are optional
        and are not verified. We do not sell account data. Email is sent only for verification,
        password recovery, and security notices about the account.
      </p>
      <p>
        You can export or delete the account from Account settings. Security events are kept for up
        to a year. Uploaded files stay until you delete them or the account.
      </p>
    </Article>
  );
}
