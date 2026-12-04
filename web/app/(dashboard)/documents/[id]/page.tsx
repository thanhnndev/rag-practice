import { LegalDocument } from "@/components/shared/LegalDocument";

export default async function DocumentPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <div className="surface-scroll min-h-0 flex-1 overflow-y-auto">
      <LegalDocument id={id} />
    </div>
  );
}
