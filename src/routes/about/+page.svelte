<main>
  <article class="container">
    <p class="label">About</p>
    <h1>About This Project</h1>

    <section>
      <h2 class="label">What is Guess2Vec</h2>
      <p>
        A game where you guess a mystery word in as few tries as possible,
        visualized in 3D space. Words are turned into Word2Vec embeddings with
        hundreds of dimensions, then reduced to 3D coordinates and plotted.
      </p>
    </section>

    <hr class="divider"/>

    <section>
      <h2 class="label">How to Play</h2>
      <p>
        Use the two bounding words as a reference and guess a word that fits
        somewhere between them. The closer your guess lands to the mystery
        point, the better.
      </p>
    </section>

    <hr class="divider"/>

    <section>
      <h2 class="label">How It Works</h2>
      <p>
        A model is trained on words and their contexts using Word2Vec. The
        embeddings are reduced with PCA, then UMAP, to keep as much contextual
        accuracy as possible while compressing to 3D. Each guess is plotted at
        its own coordinates relative to the mystery word.
      </p>
    </section>

    <hr class="divider"/>

    <section>
      <h2 class="label">Why</h2>
      <p>
        This project was built to learn about language model embeddings, word
        vectors, web-based graphics, and front-end frameworks.
      </p>
    </section>
  </article>
</main>

<style>
  main {
    display: flex;
    justify-content: center;
    padding: 4rem 2rem;
  }

  .container {
    max-width: 65ch;
  }

  .label {
    font-size: 0.75rem;
    font-weight: normal;
    text-transform: uppercase;
    letter-spacing: 0.15em;
    color: var(--text-dim);
    margin: 0 0 0.5rem;
  }

  h1 {
    font-size: 2.5rem;
    color: var(--text);
    margin: 0 0 3rem;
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

  .divider {
      width: 100%;
      border: none;
      border-top: 2px solid var(--border);
      margin: 2rem 0;
  }

</style>
