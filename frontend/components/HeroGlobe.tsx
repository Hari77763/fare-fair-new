"use client";
import { useEffect, useRef } from "react";
import * as THREE from "three";

const CITIES: [string, number, number][] = [["DEL", 28.6, 77.2], ["BOM", 19.1, 72.9], ["BLR", 13.2, 77.7], ["DXB", 25.3, 55.4], ["LHR", 51.5, -0.5], ["SIN", 1.4, 103.99], ["JFK", 40.6, -73.8], ["NRT", 35.8, 140.4], ["SYD", -33.9, 151.2]];
const ROUTES: [number, number][] = [[0, 4], [1, 3], [2, 5], [0, 6], [1, 7], [2, 8], [0, 3], [3, 4], [5, 7]];
const R = 1.6;
const toVec = (lat: number, lon: number, r = R) => { const phi = (90 - lat) * Math.PI / 180, th = (lon + 180) * Math.PI / 180; return new THREE.Vector3(-r * Math.sin(phi) * Math.cos(th), r * Math.cos(phi), r * Math.sin(phi) * Math.sin(th)); };

/** Interactive 3D globe: dotted sphere, flight arcs with travelling planes, pointer-reactive. Falls back to nothing if WebGL is unavailable. */
export default function HeroGlobe() {
  const host = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = host.current; if (!el) return;
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    let renderer: THREE.WebGLRenderer;
    try { renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" }); } catch { return; }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2)); el.appendChild(renderer.domElement);
    renderer.domElement.style.cssText = "width:100%;height:100%;display:block";
    const scene = new THREE.Scene(); const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 50); camera.position.set(0, 0, 6.2);
    const globe = new THREE.Group(); scene.add(globe);
    // inner glow sphere + wire
    globe.add(new THREE.Mesh(new THREE.SphereGeometry(R * 0.995, 48, 48), new THREE.MeshBasicMaterial({ color: 0x0f2a4d, transparent: true, opacity: 0.55 })));
    globe.add(new THREE.LineSegments(new THREE.WireframeGeometry(new THREE.SphereGeometry(R, 24, 16)), new THREE.LineBasicMaterial({ color: 0x7fb0ff, transparent: true, opacity: 0.12 })));
    // dotted surface (Fibonacci sphere)
    const N = 2200, pos = new Float32Array(N * 3), ga = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < N; i++) { const y = 1 - (i / (N - 1)) * 2, r = Math.sqrt(1 - y * y), t = ga * i; pos.set([Math.cos(t) * r * R * 1.002, y * R * 1.002, Math.sin(t) * r * R * 1.002], i * 3); }
    const dg = new THREE.BufferGeometry(); dg.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    globe.add(new THREE.Points(dg, new THREE.PointsMaterial({ color: 0xbcd4ff, size: 0.018, transparent: true, opacity: 0.7, sizeAttenuation: true })));
    // cities
    const cityMat = new THREE.MeshBasicMaterial({ color: 0x3ddc97 }); const vecs = CITIES.map(([, la, lo]) => toVec(la, lo));
    vecs.forEach((v, i) => { const m = new THREE.Mesh(new THREE.SphereGeometry(i < 3 ? 0.04 : 0.03, 12, 12), cityMat); m.position.copy(v); globe.add(m); });
    // arcs + planes
    const planes: { m: THREE.Mesh; c: THREE.QuadraticBezierCurve3; o: number; s: number }[] = [];
    ROUTES.forEach(([a, b], i) => {
      const A = vecs[a], B = vecs[b], mid = A.clone().add(B).multiplyScalar(0.5).normalize().multiplyScalar(R + A.distanceTo(B) * 0.42);
      const c = new THREE.QuadraticBezierCurve3(A, mid, B);
      globe.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(c.getPoints(60)), new THREE.LineBasicMaterial({ color: 0x6aa6ff, transparent: true, opacity: 0.55 })));
      const m = new THREE.Mesh(new THREE.SphereGeometry(0.035, 10, 10), new THREE.MeshBasicMaterial({ color: 0xffffff })); globe.add(m); planes.push({ m, c, o: i / ROUTES.length, s: 0.05 + (i % 3) * 0.015 });
    });
    globe.rotation.set(0.35, -1.75, 0); // India facing the viewer
    let tx = 0, ty = 0, rx = 0, ry = 0, drag = false, lx = 0, ly = 0, spin = 0;
    const onMove = (e: PointerEvent) => { const r = el.getBoundingClientRect(); tx = ((e.clientX - r.left) / r.width - 0.5) * 0.5; ty = ((e.clientY - r.top) / r.height - 0.5) * 0.35; if (drag) { spin += (e.clientX - lx) * 0.006; globe.rotation.x = Math.max(-0.9, Math.min(0.9, globe.rotation.x + (e.clientY - ly) * 0.004)); lx = e.clientX; ly = e.clientY; } };
    const down = (e: PointerEvent) => { drag = true; lx = e.clientX; ly = e.clientY; }; const up = () => { drag = false; };
    window.addEventListener("pointermove", onMove, { passive: true }); el.addEventListener("pointerdown", down); window.addEventListener("pointerup", up);
    const resize = () => { const w = el.clientWidth, h = el.clientHeight; renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); };
    const ro = new ResizeObserver(resize); ro.observe(el); resize();
    let visible = true, raf = 0, last = performance.now(), t = 0;
    const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; }, { threshold: 0 }); io.observe(el);
    const loop = (now: number) => {
      raf = requestAnimationFrame(loop); if (!visible || document.hidden) { last = now; return; }
      const dt = Math.min(0.05, (now - last) / 1000); last = now; t += dt;
      if (!reduce && !drag) spin += dt * 0.12;
      globe.rotation.y = -1.75 + spin; rx += (tx - rx) * 0.06; ry += (ty - ry) * 0.06; globe.position.set(rx * 0.5, -ry * 0.5, 0); camera.rotation.y = -rx * 0.12; camera.rotation.x = -ry * 0.1;
      planes.forEach((p) => { const k = reduce ? 0.5 : (t * p.s + p.o) % 1; p.m.position.copy(p.c.getPoint(k)); });
      renderer.render(scene, camera);
    };
    raf = requestAnimationFrame(loop);
    return () => { cancelAnimationFrame(raf); ro.disconnect(); io.disconnect(); window.removeEventListener("pointermove", onMove); window.removeEventListener("pointerup", up); el.removeEventListener("pointerdown", down);
      scene.traverse((o: any) => { o.geometry?.dispose?.(); o.material?.dispose?.(); }); renderer.dispose(); renderer.domElement.remove(); };
  }, []);
  return <div ref={host} aria-hidden className="absolute right-[-6%] top-[44%] hidden h-[440px] w-[440px] -translate-y-1/2 cursor-grab opacity-0 transition-opacity duration-1000 md:block lg:right-[2%] lg:h-[470px] lg:w-[470px]" style={{ opacity: 1 }} />;
}
