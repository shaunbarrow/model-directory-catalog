import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { OBJLoader } from 'three/addons/loaders/OBJLoader.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { ThreeMFLoader } from 'three/addons/loaders/3MFLoader.js';
import { PLYLoader } from 'three/addons/loaders/PLYLoader.js';
import { FBXLoader } from 'three/addons/loaders/FBXLoader.js';

const material = () => new THREE.MeshStandardMaterial({ color: 0x8daba1, roughness: 0.6, metalness: 0.05, side: THREE.DoubleSide });
const message = 'This model could not be previewed. It may use compressed geometry or unsupported features. You can still download the original.';
function dispose(object) {
  object?.traverse(node => {
    node.geometry?.dispose();
    for (const m of (Array.isArray(node.material) ? node.material : [node.material])) {
      if (!m) continue;
      for (const value of Object.values(m)) if (value?.isTexture) value.dispose();
      m.dispose();
    }
  });
}
async function load(entry, url, signal) {
  const manager = new THREE.LoadingManager();
  manager.setURLModifier(value => {
    if (/^(blob:|data:)/i.test(value)) return value;
    if (/^([a-z]+:|\/\/)/i.test(value)) throw Error('External model resources are blocked.');
    if (value.startsWith('/')) throw Error('Absolute model resources are blocked.');
    return '/api/resource/' + entry.id + '/' + encodeURIComponent(value);
  });
  const response = await fetch(url, {signal});
  if (!response.ok) throw Error('The model is no longer available. Scan the directory again.');
  if (Number(response.headers.get('content-length')) > 256 * 1024 * 1024) { await response.body?.cancel(); throw Error('This model exceeds the 256 MB preview limit.'); }
  const bytes = await response.arrayBuffer();
  if (bytes.byteLength > 256 * 1024 * 1024) throw Error('This model exceeds the 256 MB preview limit.');
  let object;
  try {
    switch (entry.ext) {
      case 'STL': { const geometry = new STLLoader(manager).parse(bytes); geometry.computeVertexNormals(); object = new THREE.Mesh(geometry, material()); break; }
      case 'OBJ': object = new OBJLoader(manager).parse(new TextDecoder().decode(bytes)); break;
      case 'GLB': case 'GLTF': object = (await new GLTFLoader(manager).parseAsync(bytes, '')).scene; break;
      case '3MF': object = new ThreeMFLoader(manager).parse(bytes); break;
      case 'PLY': {
        const geometry = new PLYLoader(manager).parse(bytes); geometry.computeVertexNormals();
        const m = material(); m.vertexColors = geometry.hasAttribute('color'); object = new THREE.Mesh(geometry, m); break;
      }
      case 'FBX': object = new FBXLoader(manager).parse(bytes, ''); break;
      default: throw Error('No built-in viewer for this format.');
    }
    const original = new THREE.Box3().setFromObject(object);
    const bounds = original.getSize(new THREE.Vector3());
    if (original.isEmpty() || ![bounds.x, bounds.y, bounds.z].every(Number.isFinite) || bounds.length() === 0) throw Error('No viewable geometry was found.');
    let triangles = 0;
    object.traverse(node => { if (node.isMesh && node.geometry) triangles += (node.geometry.index?.count ?? node.geometry.attributes.position?.count ?? 0) / 3; });
    // Display orientation only. Source bytes are never altered.
    if (entry.ext === 'STL' || entry.ext === '3MF') object.rotation.x = -Math.PI / 2;
    const group = new THREE.Group(); group.add(object);
    return { object: group, triangles: Math.floor(triangles), bounds: [bounds.x, bounds.y, bounds.z] };
  } catch (error) { dispose(object); throw Error(error.message || message); }
}
function sceneFor(object) {
  const scene = new THREE.Scene(); scene.background = new THREE.Color(0xe8ede6);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x687970, 2.2));
  const key = new THREE.DirectionalLight(0xffffff, 3.1); key.position.set(5, 9, 6); scene.add(key);
  const fill = new THREE.DirectionalLight(0xd8e7ff, 1.6); fill.position.set(-6, 3, -5); scene.add(fill);
  scene.add(object); return scene;
}
function frame(object, camera, controls) {
  object.position.set(0, 0, 0); object.updateMatrixWorld(true);
  let box = new THREE.Box3().setFromObject(object);
  object.position.sub(box.getCenter(new THREE.Vector3())); object.updateMatrixWorld(true);
  box = new THREE.Box3().setFromObject(object);
  const size = box.getSize(new THREE.Vector3());
  const radius = Math.max(size.length() / 2, 0.00001);
  const limitingAngle = Math.min(camera.fov, 2 * THREE.MathUtils.radToDeg(Math.atan(Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * camera.aspect)));
  const distance = radius / Math.sin(THREE.MathUtils.degToRad(limitingAngle / 2)) * 1.1;
  camera.near = radius / 1000; camera.far = distance + radius * 100;
  camera.position.set(distance * 0.65, distance * 0.42, distance * 0.72); camera.lookAt(0, 0, 0); camera.updateProjectionMatrix();
  if (controls) { controls.target.set(0, 0, 0); controls.update(); }
}
let thumbRenderer, chain = Promise.resolve();
export function thumbnail(entry, url, signal) {
  const task = async () => {
    let model;
    try {
      if (!thumbRenderer) { thumbRenderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true }); thumbRenderer.setSize(360, 360); }
      model = await load(entry, url, signal);
      const scene = sceneFor(model.object), camera = new THREE.PerspectiveCamera(40, 1, 0.01, 1000);
      frame(model.object, camera); thumbRenderer.render(scene, camera);
      return thumbRenderer.domElement.toDataURL('image/jpeg', 0.8);
    } finally { dispose(model?.object); }
  };
  const promise = chain.then(task, task); chain = promise.catch(() => {}); return promise;
}
export async function openViewer(container, entry, url, signal) {
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  const camera = new THREE.PerspectiveCamera(42, 1, 0.01, 1000);
  container.replaceChildren(renderer.domElement);
  const controls = new OrbitControls(camera, renderer.domElement); controls.enableDamping = true;
  let model, disposed = false, animation;
  let scene = new THREE.Scene(); scene.background = new THREE.Color(0xe8ede6);
  const resize = () => {
    const width = Math.max(container.clientWidth, 1), height = Math.max(container.clientHeight, 1);
    renderer.setSize(width, height); camera.aspect = width / height; camera.updateProjectionMatrix();
  };
  const observer = new ResizeObserver(resize); observer.observe(container); resize();
  const cleanup = () => { disposed = true; cancelAnimationFrame(animation); observer.disconnect(); controls.dispose(); dispose(model?.object); renderer.dispose(); renderer.domElement.remove(); };
  try {
    model = await load(entry, url, signal);
    if (disposed) { dispose(model.object); return null; }
    scene = sceneFor(model.object); frame(model.object, camera, controls);
    function animate() { if (disposed) return; animation = requestAnimationFrame(animate); controls.update(); renderer.render(scene, camera); }
    animate();
    return { dispose: cleanup, fit: () => frame(model.object, camera, controls),
      rotate: () => { model.object.rotation.x += Math.PI / 2; frame(model.object, camera, controls); },
      wireframe: enabled => model.object.traverse(node => { for (const m of (Array.isArray(node.material) ? node.material : [node.material])) if (m && 'wireframe' in m) m.wireframe = enabled; }),
      triangles: model.triangles, bounds: model.bounds };
  } catch (error) { cleanup(); throw Error(error.message || message); }
}
