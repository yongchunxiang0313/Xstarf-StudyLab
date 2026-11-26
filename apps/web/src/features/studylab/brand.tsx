/** Official Xstarf mark from Brand Kit V1.0. Files are copied, not redrawn. */
export const brandAssets = {
  mark: "/brand/symbol-mono-white.svg",
  icon: "/favicon.svg",
  appleTouchIcon: "/apple-touch-icon.png",
  icon192: "/icon-192.png",
  icon512: "/icon-512.png",
  manifest: "/site.webmanifest",
} as const;

/** Mono White. On a light surface the same file sits on the official black plate. */
export function BrandMark({ surface }: { surface: "dark" | "light" }) {
  return (
    <span
      className={`brand-symbol${surface === "light" ? " brand-symbol-plate" : ""}`}
      aria-hidden="true"
    >
      <img src={brandAssets.mark} alt="" width={40} height={40} />
    </span>
  );
}
