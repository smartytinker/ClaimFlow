import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <div className="py-20 text-center">
      <p className="font-mono text-sm text-ink-faint">404</p>
      <h1 className="mt-2 text-xl font-semibold">No claim on file for this page.</h1>
      <Link to="/" className="btn mt-6">Back to dashboard</Link>
    </div>
  );
}
