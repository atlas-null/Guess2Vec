<script>
  // Table of contents entries, in page order. level 1 = main headings, level 2 = topics under them.
  const toc = [
    { id: 'about-this-project', title: 'About This Project', level: 1 },
    { id: 'what-is-guess2vec', title: 'What is GUESS2VEC', level: 2 },
    { id: 'how-to-play', title: 'How to Play', level: 2 },
    { id: 'how-it-works', title: 'How It Works', level: 2 },
    { id: 'why', title: 'Why', level: 2 },
    { id: 'project-specifics', title: 'Project Specifics', level: 1 },
    { id: 'data-sets', title: 'The Data Sets', level: 2 },
    { id: 'model-training', title: 'The Model Training', level: 2 },
    { id: 'website', title: 'The Website', level: 2 },
  ];

  /** Starts slow, speeds up, then slows down into the target. */
  const easeInOutCubic = (/** @type {number} */ t) =>
    t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;

  let scrollFrame = 0;

  /**
   * Eases the page to a topic's heading. Longer distances take a little longer (0.5–1.1s).
   * Jumps instantly if the user's system asks for reduced motion.
   * @param {MouseEvent} event
   * @param {string} id
   */
  function goTo(event, id) {
    event.preventDefault();
    const heading = document.getElementById(id);
    if (!heading) return;

    // stop where the heading's scroll-margin-top leaves room above it, within the page
    const margin = parseFloat(getComputedStyle(heading).scrollMarginTop) || 0;
    const maxScroll = document.documentElement.scrollHeight - window.innerHeight;
    const start = window.scrollY;
    const target = Math.min(Math.max(heading.getBoundingClientRect().top + start - margin, 0), maxScroll);
    const distance = target - start;

    cancelAnimationFrame(scrollFrame);
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches || Math.abs(distance) < 1) {
      window.scrollTo(0, target);
      return;
    }

    const duration = Math.min(Math.max(500 + Math.abs(distance) * 0.25, 500), 1100);
    const startTime = performance.now();

    // the user scrolling by themselves takes over immediately
    const stop = () => {
      cancelAnimationFrame(scrollFrame);
      window.removeEventListener('wheel', stop);
      window.removeEventListener('touchstart', stop);
      window.removeEventListener('keydown', stop);
    };
    window.addEventListener('wheel', stop, { passive: true });
    window.addEventListener('touchstart', stop, { passive: true });
    window.addEventListener('keydown', stop);

    const step = (/** @type {number} */ now) => {
      const progress = Math.min((now - startTime) / duration, 1);
      window.scrollTo(0, start + distance * easeInOutCubic(progress));
      if (progress < 1) scrollFrame = requestAnimationFrame(step);
      else stop();
    };
    scrollFrame = requestAnimationFrame(step);
  }
</script>

<main>
  <aside class="toc">
    <nav aria-label="On this page">
      <p class="toc-title">Contents</p>
      <ul>
        {#each toc as item (item.id)}
          <li class="level-{item.level}">
            <a href="#{item.id}" onclick={(event) => goTo(event, item.id)}>{item.title}</a>
          </li>
        {/each}
      </ul>
    </nav>
  </aside>

  <article class="container">
    <p class="label">About</p>
    <h1 id="about-this-project">About This Project</h1>

    <section>
      <h2 class="label" id="what-is-guess2vec">What is GUESS2VEC</h2>
      <p>
        GUESS2VEC is a game where you place words in 3D space around a set of compass
        words, then see how close you came to where a model called WORD2VEC puts them.
      </p>
      <p>
        The name GUESS2VEC is a play on WORD2VEC (Word-to-Vector).
      </p>
    </section>

    <hr class="divider"/>

    <section>
      <h2 class="label" id="how-to-play">How to Play</h2>
      <p>
        Use the compass words at the ends of each axis as a reference and drag each of
        your five words to where you think it belongs. A bullseye earns 100 points, a
        near miss 50, and landing in the same region 20.
      </p>
    </section>

    <hr class="divider"/>

    <section>
      <h2 class="label" id="how-it-works">How It Works</h2>
      <p>
        A model is trained on a large collection of text and assigns each word a set of
        values based on the contexts it appears in. Comparing these values tells us how
        related two words are.
      </p>
      <p>
        A word's position on each axis depends on how much more related it is to one
        compass word than the other, so it sits closer to the end it fits best.
      </p>
    </section>

    <hr class="divider"/>

    <section>
      <h2 class="label" id="why">Why</h2>
      <p>
        This project was built to learn about language model embeddings, word
        vectors, web-based graphics, and front-end frameworks.
      </p>
    </section>

    <hr class="divider-wide"/>

    <p class="label">Specifics</p>
    <h2 class="subtitle" id="project-specifics">Project Specifics</h2>

    <section>
      <h2 class="label" id="data-sets">The Data Sets</h2>
      <p>
        The data comes from English and Simple English Wikipedia articles, along with
        short image captions from the COCO data set, with unnecessary details removed,
        such as hyperlinks, sources, and comments. This leaves plain text that we can
        train a model on. Names are tagged separately during training and kept out of the game,
        and the words used in the game are limited to common words and short phrases.
      </p>
    </section>

    <hr class="divider"/>

    <section>
      <h2 class="label" id="model-training">The Model Training</h2>
      <p>
        WORD2VEC is a small embedding model whose goal is to represent words as vectors:
        lists of numbers (150 per word) learned from the contexts each word appears in.
        Words that are used in similar contexts end up with similar vectors.
      </p>
      <p>
        The model is trained on this text. More specifically, it reads
        through sentences and, for each word, tries to predict the words that appear near
        it. After each guess, it slightly adjusts the values it assigns to the words, so
        its predictions become more accurate with each pass over the data.
      </p>
      <p>
        Similar vectors are good at finding words of the same kind, but weaker at words
        that simply go together. To help with that, we also count how often words appear
        in the same sentence.
      </p>
    </section>

    <hr class="divider"/>

    <section>
      <h2 class="label" id="website">The Website</h2>
      <p>
        The website is built with SvelteKit, using HTML, CSS, JavaScript, and some
        TypeScript from SvelteKit's default setup. Vite runs the development server and
        builds the site, and the 3D graphics use Three.js, which renders with WebGL.
        There is no server behind the game, so everything runs in your browser.
      </p>
      <p>
        Text comes from English and Simple English Wikipedia contributors
        (<a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>) and
        the <a href="https://cocodataset.org/dataset/termsofuse.htm">COCO Consortium</a>
        train2017 captions (<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>).
        Sound effects are from <a href="https://pixabay.com/sound-effects/">Pixabay</a>, used under the
        <a href="https://pixabay.com/service/license-summary/">Pixabay Content License</a>.
      </p>
    </section>
  </article>
</main>

<style>
  /* three columns: sidebar | article | empty, so the article stays centered.
     The gap is wider than the wide divider's overhang, so the two never overlap. */
  main {
    display: grid;
    grid-template-columns: 1fr minmax(0, 65ch) 1fr;
    column-gap: 6rem;
    padding: 4rem 2rem;
    /* the wide divider sticks out past the column; on narrow screens, trim it at the
       screen edge instead of causing sideways scrolling */
    overflow-x: clip;
  }

  .container {
    grid-column: 2;
  }

  /* jumping to a topic leaves a little room above its heading (and the small label above
     the two main headings) */
  [id] {
    scroll-margin-top: 2rem;
  }
  h1, .subtitle {
    scroll-margin-top: 3.5rem;
  }

  /* ---------- sidebar table of contents ---------- */
  .toc {
    grid-column: 1;
    justify-self: center; /* centered in the space left of the article */
    align-self: start;
    position: sticky; /* stays in view while the page scrolls */
    top: 2rem;
  }

  .toc-title {
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.15em;
    color: var(--text-dim);
    margin: 0 0 0.75rem;
  }

  .toc ul {
    list-style: none;
    margin: 0;
    padding: 0;
  }

  .toc a {
    display: block;
    padding: 0.3rem 0;
    font-size: 0.8rem;
    color: var(--text-dim);
    text-decoration: none;
    transition: color 0.3s ease;
  }

  /* main headings: slightly bigger, bolder and brighter than the topics under them */
  .toc .level-1 a {
    font-size: 0.9rem;
    font-weight: 600;
    color: var(--text-muted);
  }
  .toc .level-1:not(:first-child) {
    margin-top: 0.75rem;
  }

  /* topics: indented under their main heading */
  .toc .level-2 a {
    padding-left: 1rem;
  }

  .toc a:hover {
    color: var(--accent-text);
  }

  @media (prefers-reduced-motion: reduce) {
    .toc a {
      transition: none;
    }
  }

  /* not enough room beside the article: hide the sidebar and use one column */
  @media (max-width: 600px) {
    main {
      padding: 2rem 1.25rem;
    }
  }

  @media (max-width: 1280px) {
    main {
      grid-template-columns: minmax(0, 65ch);
      justify-content: center;
      column-gap: 0;
    }
    .container {
      grid-column: 1;
    }
    .toc {
      display: none;
    }
  }

  .label {
    font-size: 0.75rem;
    font-weight: normal;
    text-transform: uppercase;
    letter-spacing: 0.15em;
    color: var(--accent-text);
    margin: 0 0 0.5rem;
  }

  h1 {
    font-size: 1.75rem; /* same size as "Project Specifics" */
    color: var(--text);
    margin: 0 0 3rem;
    text-wrap: balance;
  }

  /* second-level heading ("Project Specifics"): smaller than the page title */
  .subtitle {
    font-size: 1.75rem;
    color: var(--text);
    margin: 0 0 2.5rem;
    text-wrap: balance;
  }

  section {
    margin-bottom: 2.5rem;
  }

  section p {
    color: var(--text-body);
    line-height: 1.75;
    margin: 0;
    text-wrap: pretty;
  }

  /* indent the first line of every paragraph after the first in a section, like a tab */
  section p + p {
    text-indent: 2em;
  }

  .divider, .divider-wide {
    border: none;
    border-top: 2px solid var(--border);
    margin: 2rem 0;
  }

  /* 25% wider than the column: equal negative margins stretch it out both sides,
     so it stays centered */
  .divider-wide {
    margin: 5rem -12.5%;
  }

</style>
