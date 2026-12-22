import { RefObject, useEffect, useRef } from 'react';

const FOCUSABLE = 'button:not([disabled]), input:not([disabled]), [href], [tabindex]:not([tabindex="-1"])';

// Keyboard behaviour shared by the modals: initial focus, Tab trap, Escape, focus return
export function useModal(initialFocus: RefObject<HTMLElement | null>, onClose: () => void) {
  const dialogRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    const emptySlots = () => Array.from(document.querySelectorAll<HTMLElement>('[data-empty-slot]'));
    const slotIndex = opener ? emptySlots().indexOf(opener) : -1;
    initialFocus.current?.focus();

    return () => {
      if (opener?.isConnected) {
        opener.focus();
        return;
      }
      // The opening slot has been filled: go to the next empty slot, or else to Optimise
      const slots = emptySlots();
      const next = slots[slotIndex] ?? slots[0] ?? document.querySelector<HTMLElement>('[data-optimise]');
      next?.focus();
    };
  }, [initialFocus]);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault();
        onClose();
        return;
      }
      const dialog = dialogRef.current;
      if (e.key !== 'Tab' || !dialog) return;
      const items = dialog.querySelectorAll<HTMLElement>(FOCUSABLE);
      const first = items[0];
      const last = items[items.length - 1];
      const active = document.activeElement;
      const outside = !dialog.contains(active) || active === dialog;
      if (e.shiftKey && (outside || active === first)) {
        e.preventDefault();
        last?.focus();
      } else if (!e.shiftKey && (!dialog.contains(active) || active === last)) {
        e.preventDefault();
        first?.focus();
      }
    }
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  return dialogRef;
}
