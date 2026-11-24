import { cloneElement, isValidElement, useId, type ReactNode } from "react";
import { BookOpen, X, Check, ArrowUpRight } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { useLab } from "./store";

export function PageHeading({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow?: string;
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
        <h1>{title}</h1>
        <p className="page-description">{description}</p>
      </div>
      {action && <div className="heading-actions">{action}</div>}
    </div>
  );
}
export function Empty({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty-state">
      <span className="empty-icon">
        <BookOpen size={24} />
      </span>
      <h3>{title}</h3>
      <p>{description}</p>
      {action}
    </div>
  );
}
export function Modal({
  title,
  description,
  open,
  onClose,
  children,
  wide = false,
}: {
  title: string;
  description: string;
  open: boolean;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        if (!v) onClose();
      }}
    >
      <DialogContent className={wide ? "lab-modal lab-modal-wide" : "lab-modal"}>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        {children}
      </DialogContent>
    </Dialog>
  );
}
export function Confirm({
  title,
  description,
  open,
  onClose,
  onConfirm,
  label = "Delete",
}: {
  title: string;
  description: string;
  open: boolean;
  onClose: () => void;
  onConfirm: () => void;
  label?: string;
}) {
  return (
    <Modal title={title} description={description} open={open} onClose={onClose}>
      <div className="form-actions">
        <Button variant="outline" onClick={onClose}>
          Cancel
        </Button>
        <Button
          variant="destructive"
          onClick={() => {
            onConfirm();
            onClose();
          }}
        >
          {label}
        </Button>
      </div>
    </Modal>
  );
}
export function Field({
  label,
  children,
  hint,
}: {
  label: string;
  children: ReactNode;
  hint?: string;
}) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id} className="font-semibold">
        {label}
      </label>
      {isValidElement<{ id?: string; "aria-describedby"?: string }>(children) &&
      typeof children.type === "string"
        ? cloneElement(children, { id, ...(hint ? { "aria-describedby": `${id}-hint` } : {}) })
        : children}
      {hint && <small id={`${id}-hint`}>{hint}</small>}
    </div>
  );
}
export function CourseSelect({
  value,
  onChange,
  all = false,
}: {
  value: string;
  onChange: (v: string) => void;
  all?: boolean;
}) {
  const { data } = useLab();
  return (
    <select aria-label="Course" value={value} onChange={(e) => onChange(e.target.value)}>
      {all ? (
        <option value="all">All courses</option>
      ) : (
        <option value="" disabled>
          Select a course
        </option>
      )}
      {data.courses.map((c) => (
        <option key={c.id} value={c.id}>
          {c.code ? `${c.code} · ` : ""}
          {c.name}
        </option>
      ))}
    </select>
  );
}
export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "blue" | "green" | "amber";
}) {
  return <span className={`lab-badge badge-${tone}`}>{children}</span>;
}
export function Verification({ verified }: { verified: boolean }) {
  return (
    <Badge tone={verified ? "green" : "amber"}>
      {verified ? <Check size={11} /> : null}
      {verified ? "Verified" : "Unverified"}
    </Badge>
  );
}
export function ProgressBar({ value }: { value: number }) {
  return (
    <div
      className="progress-track"
      role="progressbar"
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <div className="progress-fill" style={{ width: `${value}%` }} />
    </div>
  );
}
export function SectionTitle({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="section-heading">
      <h2>{title}</h2>
      {children}
    </div>
  );
}
export function IconAction({
  label,
  children,
  onClick,
}: {
  label: string;
  children: ReactNode;
  onClick: () => void;
}) {
  return (
    <Button variant="ghost" size="icon" title={label} aria-label={label} onClick={onClick}>
      {children}
    </Button>
  );
}
export function Ready({ children }: { children: ReactNode }) {
  const { ready } = useLab();
  return ready ? (
    children
  ) : (
    <div className="loading-state">
      <BookOpen size={24} />
      <p>Opening your workspace…</p>
    </div>
  );
}
export function CloseAction({ onClick }: { onClick: () => void }) {
  return (
    <IconAction label="Close" onClick={onClick}>
      <X />
    </IconAction>
  );
}
export function ArrowMark() {
  return <ArrowUpRight size={16} />;
}
export function pageHead(title: string, description: string) {
  return {
    meta: [
      { title: `${title} · Xstarf StudyLab` },
      { name: "description", content: description },
      { property: "og:title", content: `${title} · Xstarf StudyLab` },
      { property: "og:description", content: description },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  };
}
