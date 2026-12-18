import { useEffect, useRef } from "react";
import type { KeyboardEvent, PointerEvent } from "react";

export function useMic(
  push: boolean,
  listening: boolean,
  send: (op: string, values: { on: boolean }) => void,
) {
  const held = useRef<string | number | null>(null);
  const finish = () => {
    if (held.current === null) return;
    held.current = null;
    send("push", { on: false });
  };
  useEffect(() => {
    window.addEventListener("blur", finish);
    return () => {
      window.removeEventListener("blur", finish);
      finish();
    };
  }, [push]);
  return {
    onPointerDown(e: PointerEvent<HTMLButtonElement>) {
      if (e.button !== 0 || !push || held.current !== null) return;
      e.currentTarget.setPointerCapture(e.pointerId);
      held.current = e.pointerId;
      send("push", { on: true });
    },
    onLostPointerCapture(e: PointerEvent<HTMLButtonElement>) {
      if (held.current === e.pointerId) finish();
    },
    onKeyDown(e: KeyboardEvent<HTMLButtonElement>) {
      if (!push || !(e.code === "Space" || e.code === "Enter")) return;
      e.preventDefault();
      if (!e.repeat && held.current === null) {
        held.current = e.code;
        send("push", { on: true });
      }
    },
    onKeyUp(e: KeyboardEvent<HTMLButtonElement>) {
      if (e.code === held.current) finish();
    },
    onBlur: finish,
    onClick() {
      if (!push) send("listen", { on: !listening });
    },
  };
}
