// A polite, visually hidden live region that exists from the first render.
//
// Screen readers announce changes to a live region reliably only when the
// region is already in the page, so views keep this mounted and update its
// message instead of inserting new status elements with their results.
export function LiveStatus({ message }: { message: string }) {
  return (
    <p role="status" aria-live="polite" aria-atomic="true" className="sr-only">
      {message}
    </p>
  );
}
