<main>
    <img src="/back1.png" alt="" class="bg" />
    <div class="blur"></div>
    <div class="scene" bind:this={container}></div>
    <div class="menu">
        <h1 class="title">Guess2Vec</h1>
        {#if webglFailed}
            <p>This game needs WebGL. Try turning on hardware acceleration or using another browser.</p>
        {/if}
    </div>
</main>

<script>
    import * as THREE from 'three';
    import { onMount } from 'svelte';
    import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
    import { FontLoader } from 'three/addons/loaders/FontLoader.js';
    import { TextGeometry } from 'three/addons/geometries/TextGeometry.js';

    // Fira Code glyphs x, y and z converted to three.js typeface JSON (see static/fonts)
    const FONT_URL = '/fonts/fira-code-xyz.typeface.json';

    const AXIS_LENGTH = 1; // axes run from -1 to 1
    const CONE_HEIGHT = 0.08;
    const CONE_RADIUS = 0.03;
    const LABEL_OFFSET = 0.14; // how far past the tip the letter's center sits
    const LABEL_SIZE = 0.12;
    const LABEL_DEPTH = 0.002; // letter thickness: a thin sheet

    const DRAG_SPEED = 0.008; // radians of rotation per pixel dragged
    const MAX_SPIN = 4 * Math.PI; // cap on throw speed, rad/s (2 turns per second)
    const RELEASE_STILL_MS = 80; // held still this long before release = no throw

    // After a throw: friction slows the spin, then a spring eases it into the nearest corner view.
    const FRICTION = 0.6; // spin loses ~45% of its speed per second while coasting
    const SETTLE_SPEED = 1.5; // rad/s; below this the spring takes over
    const SETTLE_STIFFNESS = 12; // spring strength; higher = snaps into the corner faster (always critically damped)
    const UPRIGHT_STIFFNESS = 10; // while coasting, how hard a tipped-over spin is pulled back upright
    const WORLD_UP = new THREE.Vector3(0, 1, 0);
    const SETTLE_DONE = 1e-3; // close enough to the corner (rad and rad/s) to snap and stop
    const CORNER_STEP = Math.PI / 2; // upright corner views: the start view turned by multiples of 90°

    /**
     * Builds one axis: a line from -1 to 1 and a cone at each end.
     * @param {THREE.Vector3} dir unit vector along the axis
     * @param {THREE.LineBasicMaterial} lineMat
     * @param {THREE.Material} coneMat
     * @param {THREE.BufferGeometry} coneGeo
     */
    function makeAxis(dir, lineMat, coneMat, coneGeo) {
      const group = new THREE.Group();

      const lineGeo = new THREE.BufferGeometry().setFromPoints([
        dir.clone().multiplyScalar(-AXIS_LENGTH),
        dir.clone().multiplyScalar(AXIS_LENGTH),
      ]);
      group.add(new THREE.Line(lineGeo, lineMat));

      // ConeGeometry points along +Y and is centered on its midpoint
      for (const sign of [1, -1]) {
        const tipDir = dir.clone().multiplyScalar(sign);
        const cone = new THREE.Mesh(coneGeo, coneMat);
        // put the tip exactly at ±1
        cone.position.copy(tipDir).multiplyScalar(AXIS_LENGTH - CONE_HEIGHT / 2);
        cone.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), tipDir);
        group.add(cone);
      }

      return { group, dispose: () => lineGeo.dispose() };
    }

    /** @type {HTMLDivElement} */
    let container;
    let webglFailed = $state(false);

    onMount(() => {
      const w = window.innerWidth;
      const h = window.innerHeight;
      const fov = 60;
      const near = 0.1;
      const far = 100;

      let renderer;

      try {
        renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
      }

      catch {
        webglFailed = true;
        return;
      }

      renderer.setSize(w, h);
      container.appendChild(renderer.domElement);

      const camera = new THREE.PerspectiveCamera(fov, w / h, near, far);
      camera.position.set(2, 1.5, 2);

      const scene = new THREE.Scene();

      // lights only affect the 3D letters; lines, cones and grid use unlit materials
      const ambient = new THREE.AmbientLight(0xffffff, 1.2);
      const sun = new THREE.DirectionalLight(0xffffff, 2);
      sun.position.set(3, 5, 4);
      scene.add(ambient, sun);

      // everything that spins lives in this group; the camera and lights stay put
      const world = new THREE.Group();
      scene.add(world);

      // 2x2 grid on the XZ plane, spanning -1 to 1, 10 divisions (0.2 per cell)
      const grid = new THREE.GridHelper(2 * AXIS_LENGTH, 10, 0x888888, 0x444444);
      world.add(grid);

      // every axis part uses the light gray from global.css
      const axisColor = new THREE.Color(
        getComputedStyle(document.documentElement).getPropertyValue('--text-muted').trim()
      );
      const lineMat = new THREE.LineBasicMaterial({ color: axisColor });
      const coneMat = new THREE.MeshBasicMaterial({ color: axisColor });
      const coneGeo = new THREE.ConeGeometry(CONE_RADIUS, CONE_HEIGHT, 24);
      const letterMat = new THREE.MeshStandardMaterial({ color: axisColor, roughness: 0.5 });

      /** @type {[string, THREE.Vector3][]} */
      const axisDefs = [
        ['x', new THREE.Vector3(0, 0, 1)],
        ['y', new THREE.Vector3(1, 0, 0)],
        ['z', new THREE.Vector3(0, 1, 0)],
      ];
      const axes = axisDefs.map(([, dir]) => makeAxis(dir, lineMat, coneMat, coneGeo));
      for (const axis of axes) world.add(axis.group);

      /** @type {THREE.Mesh[]} */
      const letters = [];
      /** @type {THREE.Mesh | null} the letter on the vertical axis, which turns to face the camera */
      let verticalLetter = null;
      let disposed = false;

      new FontLoader().loadAsync(FONT_URL).then((font) => {
        if (disposed) return;
        for (const [name, dir] of axisDefs) {
          const geo = new TextGeometry(name, {
            font,
            size: LABEL_SIZE,
            depth: LABEL_DEPTH,
            curveSegments: 8,
            bevelEnabled: false,
          });
          geo.center(); // position and turn the letter around its middle, not its corner
          const letter = new THREE.Mesh(geo, letterMat);
          letter.position.copy(dir).multiplyScalar(AXIS_LENGTH + LABEL_OFFSET);
          if (Math.abs(dir.y) > 0.5) {
            verticalLetter = letter; // oriented every frame in the render loop
          } else {
            // Horizontal axes: upright, facing out to the side so the axis runs through the letter
            // left to right. A letter faces +Z by default; turn it about vertical so its face is
            // perpendicular to its axis, on the side the starting camera sees.
            const facing = new THREE.Vector3().crossVectors(WORLD_UP, dir); // horizontal, ⊥ to the axis
            if (facing.dot(camera.position) < 0) facing.negate();
            letter.rotation.y = Math.atan2(facing.x, facing.z);
          }
          world.add(letter);
          letters.push(letter);
        }
      }).catch((err) => console.error('Failed to load axis label font', err));

      const camLocal = new THREE.Vector3();

      /** Spins the vertical-axis letter about that axis so its face points at the camera. */
      const faceVerticalLetter = () => {
        if (!verticalLetter) return;
        // camera position in the spinning group's own coordinates, relative to the letter
        camLocal.copy(camera.position);
        world.worldToLocal(camLocal).sub(verticalLetter.position);
        if (camLocal.x * camLocal.x + camLocal.z * camLocal.z < 1e-8) return; // camera straight above/below
        verticalLetter.rotation.set(0, Math.atan2(camLocal.x, camLocal.z), 0);
      };

      // OrbitControls is kept only for scroll/pinch zoom; dragging is handled below
      const controls = new OrbitControls(camera, renderer.domElement);
      controls.enableRotate = false;
      controls.enablePan = false;

      // Drag rotates the world.
      // - Release while moving (a throw): it coasts, slows down, then settles upright into whichever
      //   corner view it is heading toward. Any of the four corners can be landed on.
      // - Release after holding still (a placement): it stays exactly where the user put it.
      // - Pressing on it at any time stops it.
      const canvas = renderer.domElement;
      const spin = new THREE.Vector3(); // angular velocity, world space: direction = axis, length = rad/s
      const settleTarget = new THREE.Quaternion(); // corner orientation the current throw is settling into
      /** @type {'idle' | 'coasting' | 'settling'} */
      let motion = 'idle';
      const camUp = new THREE.Vector3();
      const camRight = new THREE.Vector3();
      const stepAxis = new THREE.Vector3();
      const stepQuat = new THREE.Quaternion();
      /** @type {number | null} */
      let dragPointer = null;
      let lastX = 0;
      let lastY = 0;
      let lastMoveTime = 0;

      /**
       * Turns a screen-space drag of (dx, dy) pixels into a world-space rotation vector (axis * radians).
       * Turntable style: sideways drags turn around the true vertical, so the object stays upright;
       * up/down drags tip it toward or away from the camera.
       */
      const dragToRotation = (/** @type {number} */ dx, /** @type {number} */ dy, /** @type {THREE.Vector3} */ out) => {
        camUp.copy(WORLD_UP);
        camRight.set(1, 0, 0).applyQuaternion(camera.quaternion);
        return out.copy(camUp).multiplyScalar(dx).addScaledVector(camRight, dy).multiplyScalar(DRAG_SPEED);
      };

      /** Rotates the world by a rotation vector (axis * radians). */
      const rotateWorld = (/** @type {THREE.Vector3} */ rotation) => {
        const angle = rotation.length();
        if (angle === 0) return;
        stepQuat.setFromAxisAngle(stepAxis.copy(rotation).divideScalar(angle), angle);
        world.quaternion.premultiply(stepQuat);
      };

      const onPointerDown = (/** @type {PointerEvent} */ e) => {
        if (dragPointer !== null) return;
        dragPointer = e.pointerId;
        canvas.setPointerCapture(e.pointerId);
        spin.set(0, 0, 0); // grabbing it stops any spin or settling
        motion = 'idle';
        lastX = e.clientX;
        lastY = e.clientY;
        lastMoveTime = performance.now();
      };

      const onPointerMove = (/** @type {PointerEvent} */ e) => {
        if (e.pointerId !== dragPointer) return;
        const now = performance.now();
        const dt = Math.max((now - lastMoveTime) / 1000, 1e-3);
        const rotation = dragToRotation(e.clientX - lastX, e.clientY - lastY, new THREE.Vector3());
        rotateWorld(rotation);
        // smoothed velocity so one jittery event doesn't decide the throw
        spin.lerp(rotation.divideScalar(dt), 0.5);
        lastX = e.clientX;
        lastY = e.clientY;
        lastMoveTime = now;
      };

      const onPointerUp = (/** @type {PointerEvent} */ e) => {
        if (e.pointerId !== dragPointer) return;
        dragPointer = null;
        // if the pointer was held still before letting go, don't throw it
        if (performance.now() - lastMoveTime > RELEASE_STILL_MS) spin.set(0, 0, 0);
        if (spin.length() > MAX_SPIN) spin.setLength(MAX_SPIN);
        motion = spin.lengthSq() > 0 ? 'coasting' : 'idle';
      };

      const toTargetQuat = new THREE.Quaternion();
      const toTarget = new THREE.Vector3();
      const springAccel = new THREE.Vector3();
      const frameRotation = new THREE.Vector3();
      const tiltSpin = new THREE.Vector3();
      const tiltErr = new THREE.Vector3();
      const objUp = new THREE.Vector3();

      /** Sets `out` to the shortest world-space rotation vector (axis * radians) from the current orientation to the settle target. */
      const rotationToTarget = (/** @type {THREE.Vector3} */ out) => {
        // target = q * current  =>  q = target * current^-1
        toTargetQuat.copy(world.quaternion).invert().premultiply(settleTarget);
        if (toTargetQuat.w < 0) toTargetQuat.set(-toTargetQuat.x, -toTargetQuat.y, -toTargetQuat.z, -toTargetQuat.w);
        out.set(toTargetQuat.x, toTargetQuat.y, toTargetQuat.z);
        const s = out.length();
        return s < 1e-8 ? out.multiplyScalar(2) : out.multiplyScalar((2 * Math.atan2(s, toTargetQuat.w)) / s);
      };

      const objX = new THREE.Vector3();

      /**
       * Picks the corner view to settle into: upright, with the turn around vertical rounded to the
       * nearest 90° step. It looks a little ahead along the current spin so the object settles
       * in the corner it's heading toward instead of turning back.
       */
      const beginSettling = () => {
        objX.set(1, 0, 0).applyQuaternion(world.quaternion);
        const yaw = Math.atan2(-objX.z, objX.x); // how far the x axis has turned around vertical
        const projectedYaw = yaw + spin.dot(WORLD_UP) / Math.sqrt(SETTLE_STIFFNESS);
        const cornerYaw = Math.round(projectedYaw / CORNER_STEP) * CORNER_STEP;
        settleTarget.setFromAxisAngle(WORLD_UP, cornerYaw);
        motion = 'settling';
      };

      /** Advances the post-throw motion by dt seconds. */
      const stepMotion = (/** @type {number} */ dt) => {
        if (motion === 'coasting') {
          // split the spin into turning around vertical (yaw) and tipping over (tilt)
          const yawSpeed = spin.dot(WORLD_UP);
          tiltSpin.copy(spin).addScaledVector(WORLD_UP, -yawSpeed);
          // yaw just coasts with friction
          const newYaw = yawSpeed * Math.exp(-FRICTION * dt);
          // tilt is pulled back upright by a critically damped spring
          objUp.copy(WORLD_UP).applyQuaternion(world.quaternion);
          tiltErr.crossVectors(objUp, WORLD_UP);
          const sinTilt = tiltErr.length();
          if (sinTilt > 1e-8) tiltErr.multiplyScalar(Math.atan2(sinTilt, objUp.dot(WORLD_UP)) / sinTilt);
          tiltSpin.addScaledVector(
            springAccel
              .copy(tiltErr)
              .multiplyScalar(UPRIGHT_STIFFNESS)
              .addScaledVector(tiltSpin, -2 * Math.sqrt(UPRIGHT_STIFFNESS)),
            dt
          );
          spin.copy(tiltSpin).addScaledVector(WORLD_UP, newYaw);
          if (spin.length() < SETTLE_SPEED) beginSettling();
        }
        if (motion === 'settling') {
          // critically damped spring toward the corner: accel = k * offset - 2 * sqrt(k) * velocity
          rotationToTarget(toTarget);
          springAccel
            .copy(toTarget)
            .multiplyScalar(SETTLE_STIFFNESS)
            .addScaledVector(spin, -2 * Math.sqrt(SETTLE_STIFFNESS));
          spin.addScaledVector(springAccel, dt);
          if (toTarget.length() < SETTLE_DONE && spin.length() < SETTLE_DONE) {
            world.quaternion.copy(settleTarget);
            spin.set(0, 0, 0);
            motion = 'idle';
            return;
          }
        }
        if (motion !== 'idle') rotateWorld(frameRotation.copy(spin).multiplyScalar(dt));
      };

      canvas.addEventListener('pointerdown', onPointerDown);
      canvas.addEventListener('pointermove', onPointerMove);
      canvas.addEventListener('pointerup', onPointerUp);
      canvas.addEventListener('pointercancel', onPointerUp);

      const onResize = () => {
        const w = window.innerWidth;
        const h = window.innerHeight;
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        renderer.setSize(w, h);
      };
      window.addEventListener('resize', onResize);

      const clock = new THREE.Clock();

      renderer.setAnimationLoop(() => {
        const dt = Math.min(clock.getDelta(), 0.1); // cap so a backgrounded tab doesn't jump
        controls.update();
        if (dragPointer === null) stepMotion(dt);
        faceVerticalLetter();
        renderer.render(scene, camera);
      });

      return () => {
        disposed = true;
        renderer.setAnimationLoop(null);
        window.removeEventListener('resize', onResize);
        canvas.removeEventListener('pointerdown', onPointerDown);
        canvas.removeEventListener('pointermove', onPointerMove);
        canvas.removeEventListener('pointerup', onPointerUp);
        canvas.removeEventListener('pointercancel', onPointerUp);
        controls.dispose();
        for (const axis of axes) axis.dispose();
        for (const letter of letters) letter.geometry.dispose();
        lineMat.dispose();
        coneMat.dispose();
        coneGeo.dispose();
        letterMat.dispose();
        grid.dispose();
        renderer.dispose();
        renderer.domElement.remove();
      };
    });
</script>

<style>
    :global(body) {
        margin: 0;
        overflow: hidden;
    }

    .scene {
        position: absolute;
        inset: 0;
    }

    .menu {
        position: relative;
        z-index: 1;
        pointer-events: none;
    }

    main {
        position: relative;
        height: 100vh;
        display: flex;
        justify-content: center;
        align-items: center;
        overflow: hidden;
    }

    .bg {
        position: absolute;
        inset: 0;
        width: 100%;
        height: 100%;
        object-fit: cover;
        z-index: -2;
    }

    .blur {
        position: absolute;
        inset: 0;
        background: rgba(0,0,0,0.5);
        filter: blur(30px);
        backdrop-filter: blur(10px);
        z-index: -1;
    }

    .title {
        color: white;
    }
</style>
