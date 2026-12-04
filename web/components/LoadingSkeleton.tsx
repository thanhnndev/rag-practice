export default function LoadingSkeleton({ className = "" }: { className?: string }) {
  return (
    <div className={`animate-pulse rounded-lg bg-surface-container-highest dark:bg-surface-container ${className}`} />
  );
}
