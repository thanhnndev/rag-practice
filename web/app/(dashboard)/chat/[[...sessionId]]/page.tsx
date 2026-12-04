import { ChatWorkspace } from "../ChatWorkspace";

/** Một trang duy nhất để ChatWorkspace không bị remount khi `/chat` → `/chat/[id]` (giữ được luồng POST + SSE). */
export default async function ChatUnifiedPage({
  params,
}: {
  params: Promise<{ sessionId?: string[] }>;
}) {
  const { sessionId: segments } = await params;
  const id =
    Array.isArray(segments) && segments.length > 0 ? segments[0]! : null;
  return <ChatWorkspace routeSessionId={id} />;
}
