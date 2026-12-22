import { createContext, use, useId, useLayoutEffect, useRef, type ComponentProps, type ReactNode } from "react";

const CloseContext = createContext<() => void>(() => undefined);

interface DialogProps {
  title: string;
  /** Keeps the dialog open while something is running. */
  busy?: boolean;
  onClose: () => void;
  children: ReactNode;
}

export function Dialog({ title, busy = false, onClose, children }: DialogProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useLayoutEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  async function close() {
    const element = dialog.current;
    if (!element || busy) return;
    element.classList.add("closing");
    await Promise.allSettled(element.getAnimations().map((animation) => animation.finished));
    onClose();
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        void close();
      }}
      onClose={(event) => {
        // Browsers let a second Escape close a dialog even if the first was refused.
        if (event.currentTarget.open) return;
        if (busy) event.currentTarget.showModal();
        else onClose();
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) void close();
      }}
    >
      <div className="dialog-body">
        <h2 id={titleId}>{title}</h2>
        <CloseContext value={close}>{children}</CloseContext>
      </div>
    </dialog>
  );
}

/** Closes the surrounding dialog, after running its own handler if it has one. */
export function CloseButton({ onClick, ...props }: ComponentProps<"button">) {
  const close = use(CloseContext);
  return (
    <button
      type="button"
      onClick={(event) => {
        onClick?.(event);
        close();
      }}
      {...props}
    />
  );
}
