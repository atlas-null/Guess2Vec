<main class={{ away: !active }}>
    <!-- ambient backdrop: soft blurred glows behind the scene for a sense of depth -->
    <div class="ambient" aria-hidden="true">
        <div class="glow glow-a"></div>
        <div class="glow glow-b"></div>
        <div class="glow glow-c"></div>
    </div>
    <div class="vignette" aria-hidden="true"></div>
    <div class="scene" bind:this={container}></div>
    <!-- guess panel: the current word, a row of progress squares and one button -->
    <aside class="panel" aria-live="polite">
        {#if round}
            {#if revealDone}
                <!-- once every answer is counted, the panel opens up with the final score and how it was scored -->
                <div class="final" transition:slide={{ duration: 350 }}>
                    <p class="final-label dim">Final score</p>
                    <p class="score">{roundPoints}</p>
                    <p class="tiers dim">
                        {#each TIERS as t, k (t.name)}{k ? ' · ' : ''}≤{t.maxDist} +{t.points}{/each} · quadrant +{QUADRANT_BONUS} · half +{HALF_BONUS}
                    </p>
                    <p class="tiers dim total">Total {total}</p>
                    {#if showGuessLink}
                        <button type="button" class="link dim" onclick={downloadGuesses}>Save guesses ({guessCount})</button>
                    {/if}
                </div>
            {:else if finished}
                <p class="line"><span>Round <strong>{shownPoints}</strong></span></p>
            {:else if placing}
                <p class="line"><strong class="word">{label(currentWord)}</strong></p>
            {/if}
            <!-- one square per word, white to red: outlined until placed, filled once scored -->
            <div class="progress" role="img" aria-label="{answered} of {round.words.length} words scored">
                {#each round.words as _, k (k)}
                    <span
                        class={['sq', { now: placing && k === shown - 1, done: k < answered, counted: finished && k === tallied - 1 }]}
                        style:--sq={squareColor(k)}
                    ></span>
                {/each}
            </div>
            {#if !finished}
                {#if placing}
                    <button type="button" class="main" onclick={submitWord}>SUBMIT</button>
                {:else}
                    <button type="button" class="main" onclick={placeWord}>PLACE WORD</button>
                {/if}
            {:else if revealDone}
                {#if playtest && playtestIndex + 1 >= playtest.length}
                    <p class="line dim">All {playtest.length} boards done</p>
                {:else}
                    <button type="button" class="main" onclick={() => (playtest ? nextPlaytestRound() : startRound())}>
                        New round
                    </button>
                {/if}
            {/if}
            {#if playtest}
                <p class="tiers dim">Board {playtest[playtestIndex].id} · {playtestIndex + 1}/{playtest.length}</p>
            {:else if import.meta.env.DEV}
                <p class="tiers dim">Round {round.id}{finished && round.theme ? ` · theme ${label(round.theme)}` : ''}</p>
            {/if}
            {#if notice}<p class="tiers dim">{notice}</p>{/if}
        {:else}
            <p class="line dim">{status}</p>
        {/if}
    </aside>
    <!-- drag hint, bottom left: four small arrows with a caption off their top-right corner -->
    <div class={['drag-hint', { faded: hintFaded }]} aria-hidden="true">
        <svg viewBox="0 0 48 48" width="104" height="104">
            <!-- four straight, sharp-cornered arrows with an open gap in the middle -->
            <path d="M24 15 V3 M19 8 L24 3 L29 8 M24 33 V45 M19 40 L24 45 L29 40 M15 24 H3 M8 19 L3 24 L8 29 M33 24 H45 M40 19 L45 24 L40 29" />
        </svg>
        <span>DRAG TO ROTATE</span>
    </div>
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

<script>
    // The whole game. The root layout mounts it once and keeps it alive while the player visits
    // About or Contact (active = false hides it and pauses rendering), so a round survives the trip.
    /** @type {{ active?: boolean }} */
    let { active = true } = $props();

    import * as THREE from 'three';
    import { onMount } from 'svelte';
    import { slide } from 'svelte/transition';
    import { asset, resolve } from '$app/paths';
    import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
    import { FontLoader } from 'three/addons/loaders/FontLoader.js';
    import { TextGeometry } from 'three/addons/geometries/TextGeometry.js';
    import { CSS2DRenderer, CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js';
    import { seededRng } from '#lib/game.ts';
    import { ROUNDS_VERSION, label, loadRounds } from '#lib/rounds.ts';
    import { AXES, HALF_BONUS, PLOT_WORDS, QUADRANT_BONUS, STEP, TIERS, scorePlacement, snap } from '#lib/constellation.ts';
    import { loadPlaytest } from '#lib/playtest.ts';
    import { downloadGuesses, recordRound, savedGuesses } from '#lib/guesslog.ts';
    import * as sounds from '#lib/sounds.ts';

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
    /** The camera and the point it looks at are both raised by this much, so the dome sits lower on screen. */
    const VIEW_LIFT = 0.25;

    /**
     * Game coordinates [x, y, z] to a three.js position in the spinning group.
     * @param {number[]} g
     * @param {THREE.Vector3} out
     */
    const toThree = (g, out) => out.set(0, 0, 0).addScaledVector(GAME_DIRS[0], g[0]).addScaledVector(GAME_DIRS[1], g[1]).addScaledVector(GAME_DIRS[2], g[2]);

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

    // drag hint: fades out HINT_DELAY ms after the player first grabs the world (fade length is in the CSS)
    const HINT_DELAY = 3000;
    let hintFaded = $state(false);
    /** @type {ReturnType<typeof setTimeout> | undefined} */
    let hintTimer;

    // the start screen covers the page until Play; once passed it stays gone until a full reload
    let showStart = $state(true);
    function play() {
        showStart = false;
        sounds.startup();
    }
    /** the precomputed rounds (static/data/rounds.json); one is drawn at random for each new round */
    let deck = $state.raw(/** @type {import('#lib/rounds.ts').PlayRound[] | null} */ (null));
    let round = $state.raw(/** @type {import('#lib/rounds.ts').PlayRound | null} */ (null));
    /** the player's position for each word, or null if not placed */
    let placed = $state(/** @type {(import('#lib/constellation.ts').Vec3 | null)[]} */ ([]));
    let selected = $state(-1);
    let total = $state(0);

    let status = $state('Loading…');
    /** @type {() => number} */
    let rng = Math.random;

    // On the dev server, ?playtest plays the release's fixed boards in order instead of generated rounds;
    // ?playtest=12 starts at the 12th board, otherwise it resumes after the last saved one. The store
    // key names the rounds version, so a rebuild starts again at board 1.
    const PLAYTEST_STORE = `guess2vec-playtest-next-${ROUNDS_VERSION}`;
    let playtest = $state.raw(/** @type {import('#lib/rounds.ts').PlayRound[] | null} */ (null));
    let playtestIndex = $state(0);
    const playtestRound = $derived(playtest ? playtest[playtestIndex] : null);
    let notice = $state('');
    // every finished round goes into the guess log (src/lib/guesslog.ts); the download link shows on the
    // dev server, or on the live site with ?guesses
    let showGuessLink = $state(false);
    let guessCount = $state(0);

    function nextPlaytestRound() {
      if (!playtest) return;
      playtestIndex = Math.min(playtestIndex + 1, playtest.length - 1);
      startRound();
    }

    // A round is five turns of place -> submit. PLACE WORD puts the next word at the centre, selected;
    // the player moves it, and SUBMIT scores it: its answer fades in and the word is locked. After the
    // fifth, the round's answers are counted again one by one into the final score.
    // `shown` words are on the board and the first `answered` of them are scored, so a word is waiting
    // for SUBMIT exactly when shown > answered.
    let shown = $state(0);
    let answered = $state(0);
    const placing = $derived(shown > answered);
    const finished = $derived(!!round && answered >= round.words.length);
    const currentWord = $derived(round && placing ? round.words[shown - 1] : '');
    const results = $derived(round ? round.targets.slice(0, answered).map((t, k) => scorePlacement(t, placed[k])) : []);
    const roundPoints = $derived(results.reduce((sum, r) => sum + r.points, 0));

    // Each submitted answer fades in with the plot sound, a step higher per word. After the last one
    // the final tally counts the answers again, one every TALLY_GAP ms with the same rising sound, then
    // plays a sound for how the round went and opens the final score.
    const REVEAL_FADE = 400; // ms for an answer to fade in
    const TALLY_DELAY = 900; // ms from the last answer to the start of the tally
    const TALLY_GAP = 450; // ms between counted answers
    const TALLY_PULSE = 350; // ms an answer stays enlarged while it's counted
    const GREAT_ROUND = 200; // about the player's top quarter of rounds (playtest, 2026-12-29)
    const BAD_ROUND = 80; // about the bottom 15%
    /** when each answer was revealed and counted (performance.now()), for the scene's fade and pulse */
    let answerAt = /** @type {number[]} */ ([]);
    let tallyAt = /** @type {number[]} */ ([]);
    let tallied = $state(0);
    let revealDone = $state(false);
    /** @type {ReturnType<typeof setTimeout>[]} */
    let revealTimers = [];
    const shownPoints = $derived(results.slice(0, tallied).reduce((sum, r) => sum + r.points, 0));

    function stopReveal() {
      revealTimers.forEach(clearTimeout);
      revealTimers = [];
    }

    /** Counts every answer again into the final score, then plays the round's ending sound. */
    function startTally() {
      stopReveal();
      tallied = 0;
      revealDone = false;
      const count = results.length;
      const points = roundPoints;
      for (let k = 0; k < count; k++) {
        revealTimers.push(setTimeout(() => {
          tallied = k + 1;
          tallyAt[k] = performance.now();
          sounds.plot(k);
        }, TALLY_DELAY + k * TALLY_GAP));
      }
      revealTimers.push(setTimeout(() => {
        revealDone = true;
        if (points >= GREAT_ROUND) sounds.great();
        else if (points >= BAD_ROUND) sounds.ok();
        else sounds.bad();
      }, TALLY_DELAY + (count - 1) * TALLY_GAP + 450));
    }

    /** Colour of progress square k: white for the first word, through to accent red for the last. */
    const squareColor = (/** @type {number} */ k) =>
      `color-mix(in srgb, var(--accent-hover) ${Math.round((k / (PLOT_WORDS - 1)) * 100)}%, #ffffff)`;

    function startRound() {
      stopReveal();
      revealDone = false;
      if (playtest) {
        round = playtest[playtestIndex];
        localStorage.setItem(PLAYTEST_STORE, String(playtestIndex));
      } else if (deck) {
        round = drawRound(deck);
      } else {
        return;
      }
      placed = round.words.map(() => null);
      shown = 0;
      answered = 0;
      tallied = 0;
      selected = -1;
      answerAt = [];
      tallyAt = [];
      // no word yet: the player presses PLACE WORD for the first one
    }

    // rounds already played in this browser are skipped until the whole deck has been seen
    const SEEN_STORE = `guess2vec-seen-${ROUNDS_VERSION}`;

    // The round in progress is saved on every change, so a reload picks up where the player left off
    // (same round, placed and submitted words, running total). A finished round comes back with its
    // final score open; the tally isn't replayed.
    const PROGRESS_STORE = `guess2vec-progress-${ROUNDS_VERSION}`;
    $effect(() => {
      if (!round) return;
      const progress = { mode: playtest ? 'playtest' : 'round', id: round.id, placed: $state.snapshot(placed), shown, answered, total };
      try {
        localStorage.setItem(PROGRESS_STORE, JSON.stringify(progress));
      } catch {
        // storage full or blocked: the round just won't survive a reload
      }
    });

    /** Restores the saved round in progress, if it belongs to the current deck; false if there is none. */
    function resumeRound() {
      let saved;
      try {
        saved = JSON.parse(localStorage.getItem(PROGRESS_STORE) ?? 'null');
      } catch {
        return false;
      }
      const source = playtest ? playtest : deck;
      if (!saved || !source || saved.mode !== (playtest ? 'playtest' : 'round')) return false;
      const found = source.find((r) => r.id === saved.id);
      if (!found || !Array.isArray(saved.placed) || saved.placed.length !== found.words.length) return false;
      if (playtest) playtestIndex = playtest.indexOf(found);
      round = found;
      placed = saved.placed;
      shown = Math.max(0, Math.min(found.words.length, Number(saved.shown) || 0));
      answered = Math.max(0, Math.min(shown, Number(saved.answered) || 0));
      total = Number(saved.total) || 0;
      selected = shown > answered ? shown - 1 : -1;
      answerAt = found.words.map(() => 0); // already revealed: no fade-in
      tallyAt = found.words.map(() => -1e9); // counted long ago: no pulse
      stopReveal();
      tallied = answered >= found.words.length ? answered : 0;
      revealDone = answered >= found.words.length;
      return true;
    }

    /**
     * Picks a random round this browser hasn't played yet.
     * @param {import('#lib/rounds.ts').PlayRound[]} rounds
     */
    function drawRound(rounds) {
      /** @type {Set<string>} */
      let seen;
      try {
        seen = new Set(JSON.parse(localStorage.getItem(SEEN_STORE) ?? '[]'));
      } catch {
        seen = new Set();
      }
      let fresh = rounds.filter((r) => !seen.has(r.id));
      if (!fresh.length) {
        seen.clear();
        fresh = rounds;
      }
      const pick = fresh[Math.floor(rng() * fresh.length)];
      seen.add(pick.id);
      localStorage.setItem(SEEN_STORE, JSON.stringify([...seen]));
      return pick;
    }

    /** PLACE WORD: puts the next word on the board, at the centre, and selects it. */
    function placeWord() {
      if (!round || placing || shown >= round.words.length) return;
      sounds.guess();
      placed[shown] = [0, 0, 0];
      selected = shown;
      shown += 1;
    }

    /** SUBMIT: scores the word being placed, shows its answer and locks it; after the last, the tally. */
    function submitWord() {
      if (!round || !placing) return;
      const k = answered;
      answerAt[k] = performance.now();
      sounds.plot(k);
      answered += 1;
      selected = -1;
      if (answered >= round.words.length) {
        if (playtest) localStorage.setItem(PLAYTEST_STORE, String(playtestIndex + 1));
        total += roundPoints;
        recordRound({
          at: new Date().toISOString(),
          version: ROUNDS_VERSION,
          mode: playtest ? 'playtest' : 'round',
          id: round.id,
          theme: round.theme,
          axes: round.axes,
          words: round.words,
          targets: round.targets,
          guesses: $state.snapshot(placed),
          distances: results.map((r) => Math.round(r.distance * 1000) / 1000),
          points: results.map((r) => r.points),
          total: roundPoints
        });
        guessCount += 1;
        startTally();
      }
    }

    // the game fills the window, so lock page scrolling only while the game is showing
    // (a :global(body) style would stay loaded after navigating and lock the About page too)
    $effect(() => {
      if (!active) return;
      const { margin, overflow } = document.body.style;
      document.body.style.margin = '0';
      document.body.style.overflow = 'hidden';
      return () => {
        document.body.style.margin = margin;
        document.body.style.overflow = overflow;
      };
    });

    onMount(() => {
      sounds.preloadSounds(); // download only; nothing plays before a click
      // the scene fills its container (the window below the nav bar), not the whole window
      const w = container.clientWidth || window.innerWidth;
      const h = container.clientHeight || window.innerHeight;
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
      const seed = params.get('seed');
      showGuessLink = import.meta.env.DEV || params.has('guesses');
      guessCount = savedGuesses().length;
      if (seed !== null) rng = seededRng(Number(seed));
      // ?v= versions the browser cache: a rebuilt rounds file never mixes with a cached old one
      loadRounds(asset('data/rounds.json') + `?v=${ROUNDS_VERSION}`)
        .then(async (d) => {
          deck = d;
          if (params.has('playtest')) {
            const rounds = await loadPlaytest();
            if (rounds) {
              const asked = Number(params.get('playtest'));
              const saved = Number(localStorage.getItem(PLAYTEST_STORE) ?? 0);
              const start = params.get('playtest') ? asked - 1 : saved;
              playtestIndex = Math.max(0, Math.min(rounds.length - 1, Number.isFinite(start) ? start : 0));
              playtest = rounds;
            } else {
              notice = 'Playtest boards need the dev server (npm run dev) and the constellation-general-3c release folder.';
            }
          }
          // an explicit ?playtest=N board wins over the saved round
          if ((params.get('playtest') ?? '') !== '' || !resumeRound()) startRound();
        })
        .catch((err) => {
          console.error(err);
          status = `Could not load the game data (${err.message}).`;
        });

      const camera = new THREE.PerspectiveCamera(fov, w / h, near, far);
      camera.position.set(2, 1.5 + VIEW_LIFT, 2);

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

      // faint glass dome with the grid's radius (polar angle 0 to 90°, nothing below the grid);
      // depthWrite off so the axes and grid stay visible through it
      const domeGeo = new THREE.SphereGeometry(AXIS_LENGTH, 64, 16, 0, 2 * Math.PI, 0, Math.PI / 2);
      const sphereMat = new THREE.MeshBasicMaterial({
        color: 0xffffff,
        transparent: true,
        opacity: 0.02,
        depthWrite: false
      });
      world.add(new THREE.Mesh(domeGeo, sphereMat));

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
      // the vertical axis only runs up from the grid
      const axes = axisDefs.map(([, dir]) => makeAxis(dir, lineMat, coneMat, coneGeo, dir.y < 0.5));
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
      const answerColor = new THREE.Color(css.getPropertyValue('--accent-hover').trim()); // model answers: accent red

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
      const answerMat = new THREE.MeshBasicMaterial({ color: answerColor, transparent: true });
      const dropMat = new THREE.LineBasicMaterial({ color: textColor, transparent: true, opacity: 0.3 });
      const linkMat = new THREE.LineBasicMaterial({ color: answerColor, transparent: true });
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
        // each slot has its own answer materials so the answers can fade in one at a time
        const slotAnswerMat = answerMat.clone();
        const slotLinkMat = linkMat.clone();
        const slotAnswerDropMat = answerDropMat.clone();
        const answer = new THREE.Mesh(dotGeo, slotAnswerMat);
        const answerLabel = makeLabel('answer');
        answerLabel.obj.center.set(0.5, 0); // below its dot, so it doesn't cover the player's label
        answer.add(answerLabel.obj);
        world.add(dot, answer);
        return {
          dot, hit, label, answer, answerLabel,
          drop: makeSegment(dropMat), link: makeSegment(slotLinkMat),
          answerDrop: makeSegment(slotAnswerDropMat),
          answerMat: slotAnswerMat, linkMat: slotLinkMat, answerDropMat: slotAnswerDropMat
        };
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
        if (!r) return;
        for (const c of compass) {
          const pair = r.axes[c.axis];
          const word = c.sign > 0 ? pair.pos : pair.neg;
          c.obj.visible = word !== null; // z has no - end
          if (word !== null) setText(c.el, label(word));
        }
        slots.forEach((slot, k) => {
          const p = placed[k];
          slot.dot.visible = !!p;
          slot.drop.visible = !!p;
          if (p) {
            toThree(p, slot.dot.position);
            setSegment(slot.drop, slot.dot.position, v1.copy(slot.dot.position).setY(0));
          }
          const isSelected = k === selected && k >= answered; // scored words are locked
          slot.dot.material = isSelected ? selectedMat : dotMat;
          setText(slot.label.el, label(r.words[k]));
          slot.label.el.classList.toggle('selected', isSelected);
          // a word's answer fades in when it's submitted, and swells briefly while the tally counts it
          const now = performance.now();
          const shownAnswer = k < answered;
          const fade = shownAnswer ? Math.min(1, Math.max(0, (now - answerAt[k]) / REVEAL_FADE)) : 0;
          const pulse = k < tallied ? Math.max(0, 1 - (now - tallyAt[k]) / TALLY_PULSE) : 0;
          slot.answer.visible = shownAnswer;
          slot.link.visible = shownAnswer && !!p;
          slot.answerDrop.visible = shownAnswer;
          slot.answerMat.opacity = fade;
          slot.linkMat.opacity = fade;
          slot.answerDropMat.opacity = 0.35 * fade;
          slot.answerLabel.el.style.opacity = String(fade);
          slot.answer.scale.setScalar((0.4 + 0.6 * fade) * (1 + 0.6 * pulse));
          if (shownAnswer) {
            toThree(r.targets[k], slot.answer.position);
            // line down to the floor, like the player's dots have
            setSegment(slot.answerDrop, slot.answer.position, v2.copy(slot.answer.position).setY(0));
            // the answer's label carries the points, so the panel can stay small
            setText(slot.answerLabel.el, `${label(r.words[k])} +${scorePlacement(r.targets[k], p).points}`);
            if (p) setSegment(slot.link, slot.dot.position, slot.answer.position);
          }
        });
        const sel = selected >= 0 ? placed[selected] : null;
        gizmo.visible = selected >= answered && !!sel;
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
      controls.target.set(0, VIEW_LIFT, 0);
      controls.update();

      // Portrait screens (phones) are narrower than they are tall, and the field of view is set
      // vertically, so the sphere would be cut off at the sides. Pull the camera back (and allow
      // zooming out further) by up to 2.2x on narrow screens so the sphere and compass words fit.
      let fit = 1;
      const fitCamera = (/** @type {number} */ aspect) => {
        const next = aspect < 1 ? Math.min(1 / aspect, 2.2) : 1;
        camera.position.sub(controls.target).multiplyScalar(next / fit).add(controls.target);
        controls.maxDistance = MAX_ZOOM * next;
        fit = next;
      };
      fitCamera(w / h);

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
        if (placing) {
          // only the word being placed can be picked; scored words are locked
          const words = [slots[shown - 1].hit];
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
        const low = axis === 2 ? 0 : -1; // half sphere: nothing below the grid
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
        // the first press that grabs the world starts the drag hint's countdown to fade out
        if (!hintTimer) hintTimer = setTimeout(() => (hintFaded = true), HINT_DELAY);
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
        const w = container.clientWidth;
        const h = container.clientHeight;
        if (!w || !h) return;
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        fitCamera(w / h);
        renderer.setSize(w, h);
        labelRenderer.setSize(w, h);
      };
      // follows window resizes, phone rotation and the nav bar changing height
      const resizeObserver = new ResizeObserver(onResize);
      resizeObserver.observe(container);

      const clock = new THREE.Clock();
      // behind the start screen the scene turns slowly counterclockwise (seen from above)
      // around the vertical z axis; on Play it coasts to a stop and settles into a corner view
      const IDLE_SPIN = 0.12; // rad/s
      let idling = showStart;

      renderer.setAnimationLoop(() => {
        const dt = Math.min(clock.getDelta(), 0.1); // cap so a backgrounded tab doesn't jump
        if (!active) return; // hidden behind About/Contact: keep the state, skip the work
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
        clearTimeout(hintTimer);
        renderer.setAnimationLoop(null);
        resizeObserver.disconnect();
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
        domeGeo.dispose();
        sphereMat.dispose();
        for (const slot of slots) {
          slot.drop.geometry.dispose();
          slot.link.geometry.dispose();
          slot.answerDrop.geometry.dispose();
          for (const mat of [slot.answerMat, slot.linkMat, slot.answerDropMat]) mat.dispose();
        }
        stopReveal();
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
        color: var(--accent-hover); /* model answers: accent red */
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

    /* small guess card, top right */
    .panel {
        position: absolute;
        top: 3rem;
        right: 3.5rem;
        z-index: 2;
        min-width: 10rem;
        max-width: 15rem;
        padding: 0.7rem 0.9rem 0.6rem;
        border: 1px solid var(--border);
        border-radius: 10px;
        background: rgb(0 0 0 / 0.45);
        backdrop-filter: blur(6px);
        color: var(--text-body);
        font-size: 0.85rem;
        text-align: center;
    }
    .line {
        display: flex;
        justify-content: center;
        align-items: baseline;
        gap: 0.6rem;
        margin: 0 0 0.5rem;
    }
    .line strong {
        color: var(--text);
    }
    .word {
        font-size: 1.1rem;
    }
    .dim {
        color: var(--text-dim);
    }
    .main {
        width: 100%;
        padding: 0.45rem 0.9rem;
        border: none;
        border-radius: 6px;
        background: var(--accent);
        color: var(--text-on-accent);
        font: inherit;
        letter-spacing: 0.05em;
        cursor: pointer;
        transition: background 0.2s;
    }
    .main:hover {
        background: var(--accent-hover);
    }
    .main:disabled {
        cursor: default;
        opacity: 0.6;
    }
    .tiers {
        margin: 0.45rem 0 0;
        font-size: 0.7rem;
    }
    /* small text button under the final score (guess log download) */
    .link {
        margin: 0.35rem 0 0;
        padding: 0;
        border: none;
        background: none;
        font: inherit;
        font-size: 0.7rem;
        text-decoration: underline;
        cursor: pointer;
    }
    .link:hover {
        color: var(--text);
    }
    /* drag hint, bottom left */
    .drag-hint {
        position: absolute;
        left: 3.5rem;
        bottom: 3rem;
        z-index: 2;
        pointer-events: none;
        color: var(--text-dim);
        transition: opacity 2.5s ease;
    }
    .drag-hint.faded {
        opacity: 0;
    }
    .drag-hint svg {
        display: block;
        fill: none;
        stroke: currentColor;
        stroke-width: 1.4;
        stroke-linecap: butt;
        stroke-linejoin: miter;
    }
    .drag-hint span {
        position: absolute;
        left: 100%;
        bottom: 100%;
        margin: 0 0 -1rem -0.9rem;
        font-size: 1.15rem;
        letter-spacing: 0.12em;
        white-space: nowrap;
    }
    /* progress squares: one per word, coloured white to red (--sq, set per square) */
    .progress {
        display: flex;
        justify-content: center;
        gap: 0.4rem;
        margin: 0 0 0.6rem;
    }
    .sq {
        width: 0.7rem;
        height: 0.7rem;
        box-sizing: border-box;
        border: 1.5px solid var(--sq);
        border-radius: 2px;
        opacity: 0.3;
        transition: opacity 0.25s, background-color 0.25s, transform 0.2s, box-shadow 0.2s;
    }
    .sq.now {
        opacity: 1; /* the word being placed */
    }
    .sq.done {
        opacity: 1;
        background: var(--sq);
    }
    .sq.counted {
        transform: scale(1.35); /* the answer the final tally is counting */
        box-shadow: 0 0 6px var(--sq);
    }
    /* the final score, shown once every answer is in */
    .final {
        margin-bottom: 0.7rem;
    }
    .final-label {
        margin: 0;
        font-size: 0.7rem;
        letter-spacing: 0.08em;
        text-transform: uppercase;
    }
    .score {
        margin: 0.1rem 0 0;
        font-size: 1.8rem;
        color: var(--text);
    }
    .total {
        margin-top: 0.3rem;
    }

    /* phones: a smaller card tucked into the corner, smaller scene labels and start menu */
    @media (max-width: 600px) {
        .panel {
            top: 0.6rem;
            right: 0.6rem;
            min-width: 8.5rem;
            max-width: 12rem;
            padding: 0.55rem 0.65rem 0.5rem;
            font-size: 0.75rem;
        }
        .word {
            font-size: 0.95rem;
        }
        .drag-hint {
            left: 0.8rem;
            bottom: 0.8rem;
        }
        .drag-hint svg {
            width: 68px;
            height: 68px;
        }
        .drag-hint span {
            margin: 0 0 -0.7rem -0.6rem;
            font-size: 0.8rem;
        }
        :global(.c-label) {
            font-size: 0.7rem;
        }
        .start .start-title {
            font-size: 2rem;
        }
        .start a,
        .start button {
            font-size: 1.1rem;
        }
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
        height: calc(100dvh - var(--nav-height)); /* the window below the nav bar */
        display: flex;
        justify-content: center;
        align-items: center;
        overflow: hidden;
    }

    main {
        background: var(--bg);
        isolation: isolate;
    }
    /* on About/Contact the game stays mounted but takes no space */
    main.away {
        display: none;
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
