<main>
    <!-- ambient backdrop: soft blurred glows behind the scene for a sense of depth -->
    <div class="ambient" aria-hidden="true">
        <div class="glow glow-a"></div>
        <div class="glow glow-b"></div>
        <div class="glow glow-c"></div>
    </div>
    <div class="vignette" aria-hidden="true"></div>
    <div class="scene" bind:this={container}></div>
    <aside class="panel">
        <h2>Constellation</h2>
        <p class="hint">
            Place each word where it belongs between the {half ? 'five' : 'six'} words at the ends of the axes.
            Pick a word, then drag its arrows (steps of {STEP}).
        </p>
        {#if round && data}
            <ul class="axes-key">
                {#each round.axes as pair, a (a)}
                    <li class={['axis-' + AXES[a]]}>
                        <strong>{AXES[a]}</strong>
                        {#if pair.neg !== null}
                            <span>−{data.labels[pair.neg]}</span>
                        {:else}
                            <span class="dim">(floor)</span>
                        {/if}
                        <span>+{data.labels[pair.pos]}</span>
                    </li>
                {/each}
            </ul>
            <ol class="words">
                {#each round.words as w, k (w)}
                    <li>
                        <button
                            type="button"
                            class={{ selected: k === selected && !finished }}
                            onclick={() => pickWord(k)}
                            disabled={finished}
                        >
                            <span class="word">{data.labels[w]}</span>
                            <span class="coords">{placed[k] ? fmtVec(placed[k]) : 'not placed'}</span>
                        </button>
                        {#if results[k]}
                            <span class="result">
                                {results[k].tier ?? 'Too far'} · +{results[k].points}
                                <span class="dim">(answer {fmtVec(round.targets[k])})</span>
                            </span>
                        {/if}
                    </li>
                {/each}
            </ol>
            {#if finished}
                <p class="theme">Theme: <strong>{data.labels[round.theme]}</strong></p>
            {/if}
            <p class="scorebar">
                {#if finished}<span>Round <strong>{roundPoints}</strong></span>{/if}
                <span>Total <strong>{total}</strong></span>
            </p>
            <div class="actions">
                {#if finished}
                    <button type="button" onclick={() => startRound()}>New round</button>
                {:else}
                    <button type="button" onclick={submit}>Submit ({placedCount}/{PLOT_WORDS} placed)</button>
                {/if}
            </div>
            <p class="dim tiers">
                {#each TIERS as t, k (t.name)}{k ? ' · ' : ''}{t.name} ≤{t.maxDist} +{t.points}{/each} · farther +0
            </p>
            {#if dev}
                <section class="dev">
                    <h3>Dev: remove words</h3>
                    <form onsubmit={removeWord}>
                        <input bind:value={devText} placeholder="word to remove" aria-label="Word to remove" />
                        <button type="submit">Remove</button>
                    </form>
                    {#if devMessage}<p class="dim">{devMessage}</p>{/if}
                    {#if removed.length}
                        <ul class="removed">
                            {#each removed as key (key)}
                                <li>
                                    <span>{key.replace(/_/g, ' ')}</span>
                                    <button type="button" onclick={() => restoreWord(key)} aria-label="Put back">×</button>
                                </li>
                            {/each}
                        </ul>
                        <button type="button" onclick={copyRemoved}>Copy {removed.length} keys</button>
                        <p class="dim">
                            Saved in this browser only. To make it permanent, paste the keys into
                            training/selection/game_exclude.txt and re-export.
                        </p>
                    {/if}
                </section>
            {/if}
        {:else}
            <p>{status}</p>
        {/if}
    </aside>
    <div class="menu">
        {#if webglFailed}
            <p>This game needs WebGL. Try turning on hardware acceleration or using another browser.</p>
        {/if}
    </div>
    {#if showStart}
        <!-- start screen: blurs everything behind it until the player chooses Play -->
        <nav class="start" aria-label="Start">
            <h1 class="start-title">GUESS2VEC</h1>
            <button type="button" onclick={play}>PLAY</button>
            <a href={resolve('/about')}>ABOUT</a>
            <a href={resolve('/contact')}>CONTACT</a>
        </nav>
    {/if}
</main>

<script module>
    // module scope survives in-app navigation (about -> home) but resets on a page reload
    let startPassed = false;
</script>

<script>
    import * as THREE from 'three';
    import { onMount } from 'svelte';
    import { asset, resolve } from '$app/paths';
    import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
    import { FontLoader } from 'three/addons/loaders/FontLoader.js';
    import { TextGeometry } from 'three/addons/geometries/TextGeometry.js';
    import { CSS2DRenderer, CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js';
    import { MODEL_VERSION, loadData, lookup, seededRng } from '#lib/game.ts';
    import { AXES, PLOT_WORDS, STEP, TIERS, randomConstellation, scorePlacement, snap } from '#lib/constellation.ts';

    // Fira Code glyphs x, y and z converted to three.js typeface JSON (see static/fonts)
    const FONT_URL = asset('fonts/fira-code-xyz.typeface.json');

    const AXIS_LENGTH = 1; // axes run from -1 to 1
    const CONE_HEIGHT = 0.08;
    const CONE_RADIUS = 0.03;
    const LABEL_OFFSET = 0.14; // how far past the tip the letter's center sits
    const LABEL_SIZE = 0.12;
    const LABEL_DEPTH = 0.002; // letter thickness: a thin sheet

    const DRAG_SPEED = 0.003; // radians of rotation per pixel dragged
    const MAX_SPIN = 4 * Math.PI; // cap on throw speed, rad/s (2 turns per second)
    const RELEASE_STILL_MS = 80; // held still this long before release = no throw

    // After a throw: friction slows the spin, then a spring eases it into the nearest corner view.
    const FRICTION = 0.6; // spin loses ~45% of its speed per second while coasting
    const SETTLE_SPEED = 1.5; // rad/s; below this the spring takes over
    const SETTLE_STIFFNESS = 12; // spring strength; higher = snaps into the corner faster (always critically damped)
    const UPRIGHT_STIFFNESS = 10; // while coasting, how hard a tipped-over spin is pulled back upright
    const WORLD_UP = new THREE.Vector3(0, 1, 0);

    // zoom limits: camera distance from the origin (the start view sits about 3.2 away)
    const MIN_ZOOM = 0.4; // one grid square from the center
    const MAX_ZOOM = 4;
    const SETTLE_DONE = 1e-3; // close enough to the corner (rad and rad/s) to snap and stop
    const CORNER_STEP = Math.PI / 2; // upright corner views: the start view turned by multiples of 90°

    // game axes in three.js space: x runs along three's z, y along three's x, z is up (three's y)
    const GAME_DIRS = [new THREE.Vector3(0, 0, 1), new THREE.Vector3(1, 0, 0), new THREE.Vector3(0, 1, 0)];
    const AXIS_COLORS = [0xe5484d, 0x46a758, 0x3e8ef7]; // x red, y green, z blue (gizmo arrows and axis names)
    const COMPASS_POS = 1.32; // where the + end's word sits along its axis (past the letter)
    const COMPASS_NEG = 1.16; // where the - end's word sits
    const DOT_RADIUS = 0.025;
    const GIZMO_LENGTH = 0.22; // arrow length at the starting zoom; it keeps its on-screen size when zooming
    const START_DISTANCE = Math.hypot(2, 1.5, 2);

    /**
     * Game coordinates [x, y, z] to a three.js position in the spinning group.
     * @param {number[]} g
     * @param {THREE.Vector3} out
     */
    const toThree = (g, out) => out.set(0, 0, 0).addScaledVector(GAME_DIRS[0], g[0]).addScaledVector(GAME_DIRS[1], g[1]).addScaledVector(GAME_DIRS[2], g[2]);

    /** @param {number[]} v */
    const fmtVec = (v) => `(${v.map((c) => c.toFixed(1)).join(', ')})`;

    /**
     * Builds one axis: a line from -1 to 1 and a cone at each end.
     * @param {THREE.Vector3} dir unit vector along the axis
     * @param {THREE.LineBasicMaterial} lineMat
     * @param {THREE.Material} coneMat
     * @param {THREE.BufferGeometry} coneGeo
     * @param {boolean} [bothEnds] false: only the + half, from 0 to 1
     */
    function makeAxis(dir, lineMat, coneMat, coneGeo, bothEnds = true) {
      const group = new THREE.Group();

      const lineGeo = new THREE.BufferGeometry().setFromPoints([
        dir.clone().multiplyScalar(bothEnds ? -AXIS_LENGTH : 0),
        dir.clone().multiplyScalar(AXIS_LENGTH),
      ]);
      group.add(new THREE.Line(lineGeo, lineMat));

      // ConeGeometry points along +Y and is centered on its midpoint
      for (const sign of bothEnds ? [1, -1] : [1]) {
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

    // the start screen covers the page until Play; once passed it stays gone until a full reload
    let showStart = $state(!startPassed);
    function play() {
        startPassed = true;
        showStart = false;
    }
    let data = $state.raw(/** @type {import('#lib/game.ts').GameData | null} */ (null));
    let round = $state.raw(/** @type {import('#lib/constellation.ts').Constellation | null} */ (null));
    /** the player's position for each word, or null if not placed */
    let placed = $state(/** @type {(import('#lib/constellation.ts').Vec3 | null)[]} */ ([]));
    let selected = $state(-1);
    let finished = $state(false);
    let total = $state(0);

    // Dev tool: shown under `npm run dev`, or on the live site with ?dev in the URL.
    // Removed words are stored by key (stable across exports) in this browser's localStorage.
    const DEV_STORE = 'guess2vec-dev-removed';
    let dev = $state(false);
    let devText = $state('');
    let devMessage = $state('');
    /** keys removed with the dev tool */
    let removed = $state(/** @type {string[]} */ ([]));
    const removedIndices = $derived.by(() => {
      if (!data) return new Set();
      const d = data;
      const index = new Map(d.keys.map((k, i) => [k, i]));
      return new Set(removed.map((k) => index.get(k)).filter((i) => i !== undefined));
    });

    /** @param {SubmitEvent} e */
    function removeWord(e) {
      e.preventDefault();
      if (!data) return;
      const i = lookup(data, devText);
      if (i < 0) {
        devMessage = `"${devText.trim()}" isn't in the word list.`;
        return;
      }
      const key = data.keys[i];
      if (removed.includes(key)) {
        devMessage = `${data.labels[i]} is already removed.`;
      } else {
        removed = [...removed, key];
        localStorage.setItem(DEV_STORE, JSON.stringify(removed));
        devMessage = `Removed ${data.labels[i]}.`;
        // if it's in the current round, deal a new one without it
        if (round && (round.theme === i || round.words.includes(i) || round.axes.some((a) => a.pos === i || a.neg === i))) {
          startRound();
          devMessage += ' It was in this round, so a new round was dealt.';
        }
      }
      devText = '';
    }

    /** @param {string} key */
    function restoreWord(key) {
      removed = removed.filter((k) => k !== key);
      localStorage.setItem(DEV_STORE, JSON.stringify(removed));
      devMessage = `Put back ${key.replace(/_/g, ' ')}.`;
    }

    async function copyRemoved() {
      try {
        await navigator.clipboard.writeText(removed.join('\n'));
        devMessage = `Copied ${removed.length} keys.`;
      } catch {
        devMessage = 'Copy failed; select the list and copy it by hand.';
      }
    }
    let status = $state('Loading…');
    /** Half-sphere mode: five compass words, no -z, everything at z >= 0. Add ?full to the URL for the whole sphere. */
    let half = $state(true);
    /** @type {() => number} */
    let rng = Math.random;

    const placedCount = $derived(placed.filter(Boolean).length);
    const results = $derived(round && finished ? round.targets.map((t, k) => scorePlacement(t, placed[k])) : []);
    const roundPoints = $derived(results.reduce((sum, r) => sum + r.points, 0));

    function startRound() {
      if (!data) return;
      round = randomConstellation(data, rng, half, removedIndices);
      placed = round.words.map(() => null);
      selected = -1;
      finished = false;
    }

    /** Select word k, putting it at the center first if it isn't placed yet. @param {number} k */
    function pickWord(k) {
      if (finished) return;
      if (!placed[k]) placed[k] = [0, 0, 0];
      selected = k;
    }

    function submit() {
      if (finished) return;
      finished = true;
      total += roundPoints;
    }

    // the game fills the window, so lock page scrolling only while this page is open
    // (a :global(body) style would stay loaded after navigating and lock the About page too)
    $effect(() => {
      const { margin, overflow } = document.body.style;
      document.body.style.margin = '0';
      document.body.style.overflow = 'hidden';
      return () => {
        document.body.style.margin = margin;
        document.body.style.overflow = overflow;
      };
    });

    onMount(() => {
      const w = window.innerWidth;
      const h = window.innerHeight;
      const fov = 60;
      const near = 0.01; // small so nearby lines aren't clipped when zoomed all the way in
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

      // HTML labels (words) drawn over the canvas, following 3D points
      const labelRenderer = new CSS2DRenderer();
      labelRenderer.setSize(w, h);
      labelRenderer.domElement.className = 'labels';
      container.appendChild(labelRenderer.domElement);

      const params = new URLSearchParams(location.search);
      half = !params.has('full');
      dev = import.meta.env.DEV || params.has('dev');
      try {
        removed = JSON.parse(localStorage.getItem(DEV_STORE) ?? '[]');
      } catch {
        removed = [];
      }
      const seed = params.get('seed');
      if (seed !== null) rng = seededRng(Number(seed));
      // ?v= versions the browser cache: a new model's files never mix with cached old ones
      const v = `?v=${MODEL_VERSION}`;
      loadData({
        meta: asset('data/meta.json') + v,
        words: asset('data/words.json') + v,
        vectors: asset('data/vectors.bin') + v,
        scores: asset('data/scores.bin') + v
      })
        .then((d) => {
          data = d;
          startRound();
        })
        .catch((err) => {
          console.error(err);
          status = `Could not load the game data (${err.message}).`;
        });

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

      // grid of 0.2 squares on the XZ plane, clipped to a disc of radius 1, with a circular rim
      const grid = circularGrid(AXIS_LENGTH, 10, 0x888888, 0x444444);
      world.add(grid.lines);

      // faint glass sphere with the grid's radius; depthWrite off so the axes and grid stay visible through it
      // half-sphere mode: only the dome above the grid (polar angle 0 to 90°)
      const sphereGeo = half
        ? new THREE.SphereGeometry(AXIS_LENGTH, 64, 16, 0, 2 * Math.PI, 0, Math.PI / 2)
        : new THREE.SphereGeometry(AXIS_LENGTH, 64, 32);
      const sphereMat = new THREE.MeshBasicMaterial({
        color: 0xffffff,
        transparent: true,
        opacity: 0.02,
        depthWrite: false
      });
      const sphere = new THREE.Mesh(sphereGeo, sphereMat);
      world.add(sphere);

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
      // in half-sphere mode the vertical axis only runs up from the grid
      const axes = axisDefs.map(([, dir]) => makeAxis(dir, lineMat, coneMat, coneGeo, !(half && dir.y > 0.5)));
      for (const axis of axes) world.add(axis.group);

      /** @type {THREE.Mesh[]} */
      const letters = [];
      /** @type {THREE.Mesh | null} the letter on the vertical axis, which turns about it to face the camera */
      let verticalLetter = null;
      /** @type {THREE.Mesh[]} letters on the horizontal axes, which always face the camera */
      const flatLetters = [];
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
          // all letters are oriented every frame in the render loop
          if (Math.abs(dir.y) > 0.5) verticalLetter = letter;
          else flatLetters.push(letter);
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

      const worldInverse = new THREE.Quaternion();
      /** Turns the horizontal-axis letters to face the camera squarely, upright on screen. */
      const faceFlatLetters = () => {
        // a child's world rotation is world * local, so local = world^-1 * camera
        worldInverse.copy(world.quaternion).invert();
        for (const letter of flatLetters) letter.quaternion.copy(worldInverse).multiply(camera.quaternion);
      };

      // ---------- game objects ----------
      const css = getComputedStyle(document.documentElement);
      const textColor = new THREE.Color(css.getPropertyValue('--text').trim());
      const accentColor = new THREE.Color(css.getPropertyValue('--accent-hover').trim());
      const answerColor = new THREE.Color(css.getPropertyValue('--accent-text').trim());

      /** @param {string} className */
      const makeLabel = (className) => {
        const el = document.createElement('div');
        el.className = `c-label ${className}`;
        const obj = new CSS2DObject(el);
        return { el, obj };
      };
      /** @param {HTMLElement} el @param {string} text */
      const setText = (el, text) => {
        if (el.textContent !== text) el.textContent = text;
      };

      // compass words at both ends of each axis
      const compass = GAME_DIRS.flatMap((dir, a) =>
        [1, -1].map((sign) => {
          const { el, obj } = makeLabel(`compass axis-${AXES[a]}`);
          obj.position.copy(dir).multiplyScalar(sign > 0 ? COMPASS_POS : -COMPASS_NEG);
          world.add(obj);
          return { el, obj, axis: a, sign };
        })
      );

      const dotGeo = new THREE.SphereGeometry(DOT_RADIUS, 16, 12);
      const hitGeo = new THREE.SphereGeometry(DOT_RADIUS * 2.5, 8, 6); // bigger, invisible: easier to click
      const hiddenMat = new THREE.MeshBasicMaterial({ visible: false });
      const dotMat = new THREE.MeshBasicMaterial({ color: textColor });
      const selectedMat = new THREE.MeshBasicMaterial({ color: accentColor });
      const answerMat = new THREE.MeshBasicMaterial({ color: answerColor });
      const dropMat = new THREE.LineBasicMaterial({ color: textColor, transparent: true, opacity: 0.3 });
      const linkMat = new THREE.LineBasicMaterial({ color: answerColor });
      const answerDropMat = new THREE.LineBasicMaterial({ color: answerColor, transparent: true, opacity: 0.35 });

      /** A two-point line whose ends can be moved every frame. @param {THREE.Material} mat */
      const makeSegment = (mat) => {
        const geo = new THREE.BufferGeometry();
        geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(6), 3));
        const line = new THREE.Line(geo, mat);
        line.frustumCulled = false; // its bounds change every frame
        world.add(line);
        return line;
      };
      /** @param {THREE.Line} line @param {THREE.Vector3} a @param {THREE.Vector3} b */
      const setSegment = (line, a, b) => {
        const attr = /** @type {THREE.BufferAttribute} */ (line.geometry.getAttribute('position'));
        attr.setXYZ(0, a.x, a.y, a.z);
        attr.setXYZ(1, b.x, b.y, b.z);
        attr.needsUpdate = true;
      };

      // one slot per word: the player's dot, a drop line to the floor, the answer dot and a line between them
      const slots = Array.from({ length: PLOT_WORDS }, (_, k) => {
        const dot = new THREE.Mesh(dotGeo, dotMat);
        const hit = new THREE.Mesh(hitGeo, hiddenMat);
        hit.userData = { kind: 'word', k };
        dot.add(hit);
        const label = makeLabel('word');
        label.obj.center.set(0.5, 1); // label sits above the dot
        dot.add(label.obj);
        const answer = new THREE.Mesh(dotGeo, answerMat);
        const answerLabel = makeLabel('answer');
        answerLabel.obj.center.set(0.5, 0); // below its dot, so it doesn't cover the player's label
        answer.add(answerLabel.obj);
        world.add(dot, answer);
        return { dot, hit, label, answer, answerLabel, drop: makeSegment(dropMat), link: makeSegment(linkMat), answerDrop: makeSegment(answerDropMat) };
      });

      // move gizmo: +x, +y and +z arrows on the selected word
      const gizmo = new THREE.Group();
      gizmo.renderOrder = 10;
      const shaftGeo = new THREE.CylinderGeometry(0.006, 0.006, GIZMO_LENGTH, 8);
      shaftGeo.translate(0, GIZMO_LENGTH / 2, 0);
      const headGeo = new THREE.ConeGeometry(0.022, 0.06, 16);
      headGeo.translate(0, GIZMO_LENGTH, 0);
      const handleGeo = new THREE.CylinderGeometry(0.04, 0.04, GIZMO_LENGTH + 0.06, 8);
      handleGeo.translate(0, (GIZMO_LENGTH + 0.06) / 2, 0);
      const gizmoMats = AXIS_COLORS.map((c) => new THREE.MeshBasicMaterial({ color: c, depthTest: false }));
      /** @type {THREE.Mesh[]} */
      const handles = [];
      GAME_DIRS.forEach((dir, a) => {
        const arrow = new THREE.Group();
        arrow.quaternion.setFromUnitVectors(WORLD_UP, dir); // the geometry points up (+y); turn it onto the axis
        for (const geo of [shaftGeo, headGeo]) {
          const mesh = new THREE.Mesh(geo, gizmoMats[a]);
          mesh.renderOrder = 10; // drawn last and on top, so the arrows are never hidden
          arrow.add(mesh);
        }
        const handle = new THREE.Mesh(handleGeo, hiddenMat);
        handle.userData = { kind: 'handle', axis: a };
        arrow.add(handle);
        handles.push(handle);
        gizmo.add(arrow);
      });
      world.add(gizmo);

      const v1 = new THREE.Vector3();
      const v2 = new THREE.Vector3();
      const gizmoWorld = new THREE.Vector3();

      /** Copies the game state onto the scene; runs every frame. */
      const syncScene = () => {
        const r = round;
        if (!r || !data) return;
        const labels = data.labels;
        for (const c of compass) {
          const pair = r.axes[c.axis];
          const word = c.sign > 0 ? pair.pos : pair.neg;
          c.obj.visible = word !== null; // the half-sphere's z has no - end
          if (word !== null) setText(c.el, labels[word]);
        }
        slots.forEach((slot, k) => {
          const p = placed[k];
          slot.dot.visible = !!p;
          slot.drop.visible = !!p;
          if (p) {
            toThree(p, slot.dot.position);
            setSegment(slot.drop, slot.dot.position, v1.copy(slot.dot.position).setY(0));
          }
          const isSelected = k === selected && !finished;
          slot.dot.material = isSelected ? selectedMat : dotMat;
          setText(slot.label.el, labels[r.words[k]]);
          slot.label.el.classList.toggle('selected', isSelected);
          slot.answer.visible = finished;
          slot.link.visible = finished && !!p;
          slot.answerDrop.visible = finished;
          if (finished) {
            toThree(r.targets[k], slot.answer.position);
            // line down to the floor, like the player's dots have
            setSegment(slot.answerDrop, slot.answer.position, v2.copy(slot.answer.position).setY(0));
            setText(slot.answerLabel.el, labels[r.words[k]]);
            if (p) setSegment(slot.link, slot.dot.position, slot.answer.position);
          }
        });
        const sel = selected >= 0 ? placed[selected] : null;
        gizmo.visible = !finished && !!sel;
        if (sel) {
          toThree(sel, gizmo.position);
          // keep the arrows the same size on screen at any zoom
          gizmo.getWorldPosition(gizmoWorld);
          gizmo.scale.setScalar(camera.position.distanceTo(gizmoWorld) / START_DISTANCE);
        }
      };

      // OrbitControls is kept only for scroll/pinch zoom; dragging is handled below
      const controls = new OrbitControls(camera, renderer.domElement);
      controls.enableRotate = false;
      controls.enablePan = false;
      controls.minDistance = MIN_ZOOM;
      controls.maxDistance = MAX_ZOOM;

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

      const raycaster = new THREE.Raycaster();
      const ndc = new THREE.Vector2();

      /**
       * What's under the pointer: a gizmo arrow, a placed word, or nothing.
       * @param {PointerEvent} e
       * @returns {{ kind: 'handle', axis: number } | { kind: 'word', k: number } | null}
       */
      const pick = (e) => {
        const rect = canvas.getBoundingClientRect();
        ndc.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
        raycaster.setFromCamera(ndc, camera);
        if (gizmo.visible) {
          const hit = raycaster.intersectObjects(handles, false)[0];
          if (hit) return /** @type {any} */ (hit.object.userData);
        }
        if (!finished) {
          const words = slots.filter((s) => s.dot.visible).map((s) => s.hit);
          const hit = raycaster.intersectObjects(words, false)[0];
          if (hit) return /** @type {any} */ (hit.object.userData);
        }
        return null;
      };

      /** @type {{ pointer: number, axis: number, start: number, x0: number, y0: number, dx: number, dy: number, len2: number } | null} */
      let axisDrag = null;

      /** Screen position in pixels of a world-space point. @param {THREE.Vector3} v @param {DOMRect} rect */
      const toScreen = (v, rect) => {
        v.project(camera);
        return { x: ((v.x + 1) / 2) * rect.width, y: ((1 - v.y) / 2) * rect.height };
      };

      /** Starts dragging the selected word along a game axis. @param {PointerEvent} e @param {number} axis */
      const beginAxisDrag = (e, axis) => {
        const p = placed[selected];
        if (!p) return;
        const rect = canvas.getBoundingClientRect();
        // how many pixels the pointer must move per world unit along this axis, on screen right now
        slots[selected].dot.getWorldPosition(v1);
        v2.copy(GAME_DIRS[axis]).applyQuaternion(world.quaternion).add(v1);
        const a = toScreen(v1, rect);
        const b = toScreen(v2, rect);
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const len2 = dx * dx + dy * dy;
        if (len2 < 1) return; // axis points straight at the camera: can't drag along it from here
        axisDrag = { pointer: e.pointerId, axis, start: p[axis], x0: e.clientX, y0: e.clientY, dx, dy, len2 };
        canvas.setPointerCapture(e.pointerId);
        canvas.style.cursor = 'grabbing';
      };

      /** @param {PointerEvent} e */
      const moveAxisDrag = (e) => {
        if (!axisDrag) return;
        const { axis, start, x0, y0, dx, dy, len2 } = axisDrag;
        const p = placed[selected];
        if (!p) return;
        const along = ((e.clientX - x0) * dx + (e.clientY - y0) * dy) / len2; // world units along the axis
        const next = [p[0], p[1], p[2]];
        const low = half && axis === 2 ? 0 : -1; // half-sphere: nothing below the grid
        next[axis] = Math.max(low, Math.min(1, snap(start + along)));
        // stay inside the sphere: back off one step at a time toward the center
        while (Math.hypot(next[0], next[1], next[2]) > 1 + 1e-9) next[axis] = snap(next[axis] - Math.sign(next[axis]) * STEP);
        if (next[axis] !== p[axis]) placed[selected] = /** @type {import('#lib/constellation.ts').Vec3} */ (next);
      };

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
        if (dragPointer !== null || axisDrag) return;
        const hit = pick(e);
        spin.set(0, 0, 0); // any press stops a spin or settling
        motion = 'idle';
        if (hit?.kind === 'handle') {
          beginAxisDrag(e, hit.axis);
          if (axisDrag) return;
        }
        if (hit?.kind === 'word') selected = hit.k;
        dragPointer = e.pointerId;
        canvas.setPointerCapture(e.pointerId);
        spin.set(0, 0, 0); // grabbing it stops any spin or settling
        motion = 'idle';
        lastX = e.clientX;
        lastY = e.clientY;
        lastMoveTime = performance.now();
      };

      const onPointerMove = (/** @type {PointerEvent} */ e) => {
        if (axisDrag) {
          if (e.pointerId === axisDrag.pointer) moveAxisDrag(e);
          return;
        }
        if (dragPointer === null) {
          // hover: show what a press would do
          const hit = pick(e);
          canvas.style.cursor = hit?.kind === 'handle' ? 'grab' : hit ? 'pointer' : '';
          return;
        }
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
        if (axisDrag && e.pointerId === axisDrag.pointer) {
          axisDrag = null;
          canvas.style.cursor = 'grab';
          return;
        }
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
        labelRenderer.setSize(w, h);
      };
      window.addEventListener('resize', onResize);

      const clock = new THREE.Clock();
      // behind the start screen the scene turns slowly counterclockwise (seen from above)
      // around the vertical z axis; on Play it coasts to a stop and settles into a corner view
      const IDLE_SPIN = 0.12; // rad/s
      let idling = showStart;

      renderer.setAnimationLoop(() => {
        const dt = Math.min(clock.getDelta(), 0.1); // cap so a backgrounded tab doesn't jump
        controls.update();
        if (idling) {
          if (showStart) {
            rotateWorld(frameRotation.copy(WORLD_UP).multiplyScalar(IDLE_SPIN * dt));
          } else {
            idling = false;
            spin.copy(WORLD_UP).multiplyScalar(IDLE_SPIN);
            motion = 'coasting';
          }
        }
        if (dragPointer === null) stepMotion(dt);
        faceVerticalLetter();
        faceFlatLetters();
        syncScene();
        renderer.render(scene, camera);
        labelRenderer.render(scene, camera);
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
        grid.geometry.dispose();
        grid.material.dispose();
        sphereGeo.dispose();
        sphereMat.dispose();
        for (const slot of slots) {
          slot.drop.geometry.dispose();
          slot.link.geometry.dispose();
          slot.answerDrop.geometry.dispose();
        }
        for (const geo of [dotGeo, hitGeo, shaftGeo, headGeo, handleGeo]) geo.dispose();
        for (const mat of [hiddenMat, dotMat, selectedMat, answerMat, dropMat, linkMat, answerDropMat, ...gizmoMats]) mat.dispose();
        labelRenderer.domElement.remove();
        renderer.dispose();
        renderer.domElement.remove();
      };
    });

    /**
     * Square grid lines on the XZ plane, each cut off where it meets a circle of the
     * given radius, plus the circle itself. The two center lines use centerColor.
     * @param {number} radius
     * @param {number} divisions
     * @param {THREE.ColorRepresentation} centerColor
     * @param {THREE.ColorRepresentation} lineColor
     */
    function circularGrid(radius, divisions, centerColor, lineColor) {
      /** @type {number[]} */
      const positions = [];
      /** @type {number[]} */
      const colors = [];
      const center = new THREE.Color(centerColor);
      const line = new THREE.Color(lineColor);
      /** @type {(x1: number, z1: number, x2: number, z2: number, color: THREE.Color) => void} */
      const push = (x1, z1, x2, z2, color) => {
        positions.push(x1, 0, z1, x2, 0, z2);
        colors.push(color.r, color.g, color.b, color.r, color.g, color.b);
      };
      const step = (2 * radius) / divisions;
      for (let i = 1; i < divisions; i++) {
        const t = -radius + i * step;
        const half = Math.sqrt(Math.max(0, radius * radius - t * t));
        const color = Math.abs(t) < 1e-9 ? center : line;
        push(t, -half, t, half, color); // line along z
        push(-half, t, half, t, color); // line along x
      }
      const segments = 128;
      for (let i = 0; i < segments; i++) {
        const a = (i / segments) * 2 * Math.PI;
        const b = ((i + 1) / segments) * 2 * Math.PI;
        push(radius * Math.cos(a), radius * Math.sin(a), radius * Math.cos(b), radius * Math.sin(b), line);
      }
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
      geometry.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
      const material = new THREE.LineBasicMaterial({ vertexColors: true });
      return { lines: new THREE.LineSegments(geometry, material), geometry, material };
    }
</script>

<style>

    .scene {
        position: absolute;
        inset: 0;
    }

    .scene :global(.labels) {
        position: absolute;
        inset: 0;
        pointer-events: none; /* clicks go through to the canvas */
    }

    :global(.c-label) {
        font-size: 0.8rem;
        white-space: nowrap;
        color: var(--text);
        text-shadow: 0 0 4px rgb(0 0 0 / 0.9);
    }
    :global(.c-label.word) {
        padding-bottom: 6px;
    }
    :global(.c-label.word.selected) {
        color: var(--accent-text);
        font-weight: 600;
    }
    :global(.c-label.answer) {
        padding-top: 6px;
        color: var(--accent-text);
        font-style: italic;
    }
    :global(.c-label.compass) {
        font-weight: 600;
    }
    :global(.axis-x) { --axis: #e5484d; }
    :global(.axis-y) { --axis: #46a758; }
    :global(.axis-z) { --axis: #3e8ef7; }
    :global(.c-label.compass) {
        color: var(--axis);
    }

    .panel {
        position: absolute;
        top: 1rem;
        left: 1rem;
        z-index: 2;
        width: 19rem;
        max-height: calc(100vh - 2rem);
        overflow-y: auto;
        padding: 1rem;
        border: 1px solid var(--border);
        border-radius: 8px;
        background: rgb(0 0 0 / 0.45);
        backdrop-filter: blur(6px);
        color: var(--text-body);
        font-size: 0.9rem;
    }
    .panel h2 {
        margin: 0 0 0.4rem;
        color: var(--text);
        font-size: 1.1rem;
    }
    .hint,
    .dim {
        color: var(--text-dim);
    }
    .hint {
        margin: 0 0 0.75rem;
    }
    .axes-key {
        list-style: none;
        margin: 0 0 0.75rem;
        padding: 0;
    }
    .axes-key li {
        display: grid;
        grid-template-columns: 1.2rem 1fr 1fr;
        gap: 0.4rem;
    }
    .axes-key strong {
        color: var(--axis);
    }
    .words {
        list-style: none;
        margin: 0 0 0.75rem;
        padding: 0;
        display: grid;
        gap: 0.35rem;
    }
    .words button {
        width: 100%;
        display: flex;
        justify-content: space-between;
        gap: 0.5rem;
        padding: 0.35rem 0.6rem;
        border: 1px solid var(--border);
        border-radius: 6px;
        background: var(--surface);
        color: var(--text);
        font: inherit;
        cursor: pointer;
    }
    .words button.selected {
        border-color: var(--accent-hover);
    }
    .words button:disabled {
        cursor: default;
    }
    .coords {
        color: var(--text-muted);
        font-variant-numeric: tabular-nums;
    }
    .result {
        display: block;
        padding: 0.15rem 0.6rem 0;
        color: var(--accent-text);
        font-size: 0.8rem;
    }
    .theme {
        margin: 0 0 0.5rem;
    }
    .theme strong {
        color: var(--text);
    }
    .scorebar {
        display: flex;
        gap: 1rem;
        margin: 0 0 0.6rem;
    }
    .scorebar strong {
        color: var(--text);
    }
    .actions button {
        padding: 0.4rem 0.9rem;
        border: none;
        border-radius: 6px;
        background: var(--accent);
        color: var(--text-on-accent);
        font: inherit;
        cursor: pointer;
    }
    .actions button:hover {
        background: var(--accent-hover);
    }
    .dev {
        margin-top: 0.9rem;
        padding-top: 0.75rem;
        border-top: 1px dashed var(--border);
    }
    .dev h3 {
        margin: 0 0 0.4rem;
        font-size: 0.85rem;
        color: var(--text-muted);
    }
    .dev form {
        display: flex;
        gap: 0.4rem;
        margin-bottom: 0.4rem;
    }
    .dev input {
        flex: 1;
        min-width: 0;
        padding: 0.3rem 0.5rem;
        border: 1px solid var(--border);
        border-radius: 6px;
        background: var(--surface);
        color: var(--text);
        font: inherit;
    }
    .dev button {
        padding: 0.3rem 0.6rem;
        border: 1px solid var(--border);
        border-radius: 6px;
        background: var(--surface-2);
        color: var(--text);
        font: inherit;
        cursor: pointer;
    }
    .removed {
        list-style: none;
        margin: 0 0 0.5rem;
        padding: 0;
        display: flex;
        flex-wrap: wrap;
        gap: 0.3rem;
    }
    .removed li {
        display: flex;
        align-items: center;
        gap: 0.25rem;
        padding: 0.1rem 0.2rem 0.1rem 0.5rem;
        border: 1px solid var(--border);
        border-radius: 999px;
        font-size: 0.8rem;
    }
    .removed li button {
        padding: 0 0.35rem;
        border: none;
        background: none;
    }
    .tiers {
        margin: 0.6rem 0 0;
        font-size: 0.75rem;
    }

    /* start screen: covers the whole window (nav bar included) and blurs it */
    .start {
        position: fixed;
        inset: 0;
        z-index: 100;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        gap: 1.25rem;
        background: rgb(0 0 0 / 0.35);
        backdrop-filter: blur(12px);
        -webkit-backdrop-filter: blur(12px);
    }
    .start a,
    .start button {
        padding: 0.3rem 0.8rem;
        border: none;
        background: none;
        font: inherit;
        font-size: 1.25rem;
        letter-spacing: 0.1em;
        color: var(--text-muted);
        text-decoration: none;
        cursor: pointer;
        transition: color 0.3s;
    }
    .start .start-title {
        margin: 0 0 1rem;
        padding: 0.3rem 0.8rem;
        letter-spacing: 0.1em;
        cursor: default;
        transition: color 0.3s;
        font-size: 2.5rem;
        font-weight: bold;
        color: var(--text);
    }
    .start a:hover,
    .start button:hover,
    .start .start-title:hover,
    .start a:focus-visible,
    .start button:focus-visible {
        color: var(--accent-text);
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

    main {
        background: var(--bg);
        isolation: isolate;
    }

    .ambient {
        position: absolute;
        inset: -10%;
        z-index: -2;
        filter: blur(90px);
        pointer-events: none;
    }

    .glow {
        position: absolute;
        border-radius: 50%;
        opacity: 0.55;
        animation: drift 40s ease-in-out infinite alternate;
    }

    /* a warm accent glow behind the sphere, with two dimmer ones off to the sides */
    .glow-a {
        width: 55vmax;
        height: 55vmax;
        left: calc(50% - 27.5vmax);
        top: calc(50% - 27.5vmax);
        background: radial-gradient(circle, var(--accent-dim), transparent 65%);
    }

    .glow-b {
        width: 45vmax;
        height: 45vmax;
        left: 0;
        top: 5%;
        background: radial-gradient(circle, var(--surface-2), transparent 65%);
        animation-duration: 55s;
        animation-delay: -20s;
    }

    .glow-c {
        width: 40vmax;
        height: 40vmax;
        right: 0;
        bottom: 0;
        background: radial-gradient(circle, var(--accent-dim), transparent 65%);
        opacity: 0.35;
        animation-duration: 65s;
        animation-delay: -35s;
    }

    @keyframes drift {
        from { transform: translate(-4%, -3%) scale(1); }
        to { transform: translate(4%, 3%) scale(1.12); }
    }

    /* darkens the edges so the middle reads as nearer */
    .vignette {
        position: absolute;
        inset: 0;
        z-index: -1;
        pointer-events: none;
        background: radial-gradient(ellipse at center, transparent 35%, rgb(0 0 0 / 0.55) 100%);
    }

    @media (prefers-reduced-motion: reduce) {
        .glow {
            animation: none;
        }
    }
</style>
