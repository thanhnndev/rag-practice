"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

export type DeleteSessionConfirmDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  sessionTitle?: string | null;
  onConfirm: () => void | Promise<void>;
};

export function DeleteSessionConfirmDialog({
  open,
  onOpenChange,
  sessionTitle,
  onConfirm,
}: DeleteSessionConfirmDialogProps) {
  const [busy, setBusy] = useState(false);

  async function handleConfirm() {
    setBusy(true);
    try {
      await Promise.resolve(onConfirm());
      onOpenChange(false);
    } catch {
      /* Lỗi đã được toast ở onConfirm — giữ dialog mở để người dùng sửa / thử lại */
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!busy) onOpenChange(next);
      }}
    >
      <DialogContent className="sm:max-w-md" showCloseButton={!busy}>
        <DialogHeader>
          <DialogTitle>Xóa cuộc trò chuyện?</DialogTitle>
          <DialogDescription>
            Toàn bộ tin nhắn trong phiên này sẽ bị xóa vĩnh viễn và không thể khôi phục.
            {sessionTitle?.trim() ? (
              <span className="mt-2 block font-medium text-foreground">
                「{sessionTitle.trim()}」
              </span>
            ) : null}
          </DialogDescription>
        </DialogHeader>
        <DialogFooter className="border-t border-border bg-transparent sm:justify-end">
          <Button type="button" variant="outline" disabled={busy} onClick={() => onOpenChange(false)}>
            Hủy
          </Button>
          <Button type="button" variant="destructive" disabled={busy} onClick={() => void handleConfirm()}>
            {busy ? "Đang xóa…" : "Xóa"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
