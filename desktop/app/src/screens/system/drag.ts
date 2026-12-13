/**
 * Dragging a part on the ground plane of the stage (A2, "Where does it sit?").
 *
 * Composed on top of the stage, not inside it: a capture listener on the
 * stage's host sees the pointer first; a press on the part being placed is
 * taken here (the stage never starts its orbit), anything else passes on
 * untouched. The part slides in the horizontal plane through its own centre;
 * its height stays what it is. Every move asks the screen to preview; nothing
 * is sent until the person keeps the place.
 */
import { useEffect, useRef } from "react";
import * as THREE from "three";
import { stage } from "../../stage/Stage";
import { toStage } from "../../stage/types";

interface Options {
  /** the stage ids that are the part (its copies, for a repeated part) */
  ids: string[] | null;
  /** its centre now, study metres */
  centre: () => [number, number, number] | null;
  onMove(centre: [number, number, number]): void;
  onStart?(): void;
  onEnd?(): void;
}

export function useGroundDrag(o: Options) {
  const latest = useRef(o);
  latest.current = o;
  const key = o.ids?.join("|") ?? "";

  useEffect(() => {
    if (!key) return;
    const canvas = document.querySelector<HTMLCanvasElement>(".stage-canvas");
    const host = canvas?.parentElement;
    if (!canvas || !host) return;
    const ray = new THREE.Raycaster();
    let drag: { plane: THREE.Plane; offset: THREE.Vector3; id: number } | null = null;

    const groundHit = (ev: PointerEvent, plane: THREE.Plane) => {
      const r = canvas.getBoundingClientRect();
      const ndc = new THREE.Vector2(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
      ray.setFromCamera(ndc, stage.camera);
      return ray.ray.intersectPlane(plane, new THREE.Vector3());
    };
    /** the part under the pointer, even seen through another (a part inside a box) */
    const mine = (ev: PointerEvent) => {
      const ids = latest.current.ids ?? [];
      const meshes: THREE.Object3D[] = [];
      stage.scene.traverse((o) => {
        if ((o as THREE.Mesh).isMesh && ids.includes(o.userData.bodyId)) meshes.push(o);
      });
      if (!meshes.length) return false;
      const r = canvas.getBoundingClientRect();
      ray.setFromCamera(new THREE.Vector2(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1), stage.camera);
      return ray.intersectObjects(meshes, false).length > 0;
    };

    const down = (ev: PointerEvent) => {
      if (ev.button !== 0 || !mine(ev)) return;
      const c = latest.current.centre();
      if (!c) return;
      const at = new THREE.Vector3(...toStage(c));
      const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -at.y);
      const p = groundHit(ev, plane);
      if (!p) return;
      ev.stopPropagation();
      ev.preventDefault();
      drag = { plane, offset: at.clone().sub(p), id: ev.pointerId };
      host.setPointerCapture?.(ev.pointerId);
      canvas.style.cursor = "grabbing";
      latest.current.onStart?.();
    };
    const move = (ev: PointerEvent) => {
      if (!drag) {
        // a hint that the part can be moved: the stage set "pointer"; make it a hand
        if (!ev.buttons && mine(ev)) requestAnimationFrame(() => (canvas.style.cursor = "grab"));
        return;
      }
      ev.stopPropagation();
      const p = groundHit(ev, drag.plane);
      if (!p) return;
      const s = p.add(drag.offset);
      // stage (x, y up, z) -> study (x, -z, y); the height is kept
      const c = latest.current.centre();
      latest.current.onMove([s.x, -s.z, c ? c[2] : s.y]);
    };
    const up = (ev: PointerEvent) => {
      if (!drag) return;
      ev.stopPropagation();
      host.releasePointerCapture?.(drag.id);
      drag = null;
      canvas.style.cursor = "grab";
      latest.current.onEnd?.();
    };
    host.addEventListener("pointerdown", down, true);
    host.addEventListener("pointermove", move, true);
    host.addEventListener("pointerup", up, true);
    host.addEventListener("pointercancel", up, true);
    return () => {
      host.removeEventListener("pointerdown", down, true);
      host.removeEventListener("pointermove", move, true);
      host.removeEventListener("pointerup", up, true);
      host.removeEventListener("pointercancel", up, true);
      canvas.style.cursor = "";
    };
  }, [key]);
}
