import { useEffect } from 'react';

/** Moves the glint on a pane's steel edge to the point nearest the mouse (the CSS is `.pane::after`). */
export function useMetalLight() {
  useEffect(() => {
    if (!window.matchMedia?.('(hover: hover) and (pointer: fine)').matches) return;
    let frame = 0;
    let last: PointerEvent | null = null;

    const light = () => {
      frame = 0;
      if (!last) return;
      const { clientX, clientY, target } = last;
      let pane = target instanceof Element ? target.closest<HTMLElement>('.pane') : null;
      while (pane) {
        const box = pane.getBoundingClientRect();
        pane.style.setProperty('--lx', `${Math.round(clientX - box.left)}px`);
        pane.style.setProperty('--ly', `${Math.round(clientY - box.top)}px`);
        pane = pane.parentElement?.closest<HTMLElement>('.pane') ?? null;
      }
    };
    const onMove = (e: PointerEvent) => {
      last = e;
      frame ||= requestAnimationFrame(light);
    };

    document.addEventListener('pointermove', onMove, { passive: true });
    return () => {
      document.removeEventListener('pointermove', onMove);
      cancelAnimationFrame(frame);
    };
  }, []);
}
