"use client";

interface SkeletonRowsProps {
  count?: number;
  colSpan?: number;
}

export function SkeletonRows({ count = 5, colSpan = 5 }: SkeletonRowsProps) {
  return (
    <>
      {Array.from({ length: count }).map((_, i) => (
        <tr key={i} className="animate-pulse">
          <td colSpan={colSpan} className="px-4 py-3 text-center">
            <div className="mx-auto h-4 w-48 rounded bg-surface-container-highest dark:bg-surface-container" />
          </td>
        </tr>
      ))}
    </>
  );
}