<script>
  import github from '#lib/icons/github.svg?raw';
  import globe from '#lib/icons/globe.svg?raw';
  import mail from '#lib/icons/mail.svg?raw';
</script>

<main>
    <div class="decor">
        <hr class="left-line"/>
        <hr class="right-line"/>
    </div>

    <div class="both">
        <div class="left">
            <hr class="divider"/>

            <h2 class="name"> MITCHELL GLIHA </h2>

            <ul class="info">
                <li>CS Student @ UCF</li>
                <li>Junior, Computer Science</li>
                <li>Software Development, Cybersecurity</li>
                <li></li>
            </ul>

            <ul class="socials">
                <li><a href="https://a.com" aria-label="Website">{@html globe}</a></li>
                <li><a href="https://github.com/atlas-null" aria-label="Github">{@html github}</a></li>
            </ul>

            <hr class="divider"/>
        </div>

        <div class="right">
            <hr class="divider"/>

            <h2 class="name"> JAKE LIENHART </h2>

            <ul class="info">
                <li>CS Student @ UCF</li>
                <li>Junior, Computer Science</li>
                <li>Machine Learning, Software Development</li>
                <li></li>
            </ul>

            <ul class="socials">
                <li><a href="https://a.com" aria-label="Website">{@html globe}</a></li>
                <li><a href="https://github.com/manaphoris" aria-label="Github">{@html github}</a></li>
            </ul>

            <hr class="divider"/>
        </div>
    </div>
</main>

<style>
    .both {
        display: flex;
        position: relative;
        justify-content: space-evenly;
        align-items: center;
        min-height: calc(100dvh - var(--nav-height));
    }

    .left, .right {
        /* size */
        width: 30%;
        aspect-ratio: 1 / 1;

        /* alignment */
        text-align: center;
        justify-content: center;
        align-items: center;
        display: flex;
        flex-direction: column;
        gap: 1.5rem;

        /* appearance: a faint accent-red glow behind the middle of each card */
        border-radius: 12px;
        /* closest-side: 100% is the card's edge, so the glow has fully faded before it reaches it */
        background: radial-gradient(
            circle closest-side at center,
            color-mix(in srgb, var(--accent-text) 12%, transparent) 0%,
            color-mix(in srgb, var(--accent-text) 5%, transparent) 50%,
            transparent 100%
        );

        transition: transform 0.25s, box-shadow 0.25s;
    }

    .left:hover, .right:hover {
        transform: translateY(-2px);
        box-shadow: 0 8px 25px rgba(0,0,0,0.4);
    }

    .name {
        margin: 0 0 0.5rem;
        color: var(--accent-text);
    }
    .info {
        margin-bottom: 2rem;
        color: var(--text-on-accent);
    }

    .socials {
        display: flex;
        gap: 1.25rem;
        justify-content: center;
    }
    .socials :global(svg) { width: 22px; height: 22px }
    .socials a {
        color: var(--text-muted);
        display: flex;
        transition: color 0.2s;
        fill: currentColor;
    }
    .socials a:hover {
        color: var(--accent-text);
    }

    .divider {
        width: 65%;
        border: none;
        border-top: 2px solid var(--accent-text);
        margin: 2rem 0;
    }

    .decor {
        position: absolute;
        inset: 0;
        display: flex;
        flex-direction: column;
        justify-content: center;
        align-items: center;
        gap: 50px;
        pointer-events: none;
    }
    .decor hr {
        width: 125px;
        height: 5px;
        border: none;
        border-radius: 5px;
        margin: 0;
        background: var(--border);
        box-shadow: 0 4px 5px rgba(0,0,0,0.6);

    }
    .decor .left-line { margin-right: 70px; }
    .decor .right-line { margin-left: 70px; }

    ul {
        list-style: none;
        padding: 0;
        margin: 0;
    }

    /* narrow or portrait screens: stack the two cards and let the page scroll */
    @media (max-width: 800px), (orientation: portrait) {
        .both {
            flex-direction: column;
            justify-content: center;
            gap: 2rem;
            padding: 2rem 1rem;
            box-sizing: border-box;
        }
        .left, .right {
            width: min(100%, 24rem);
            aspect-ratio: auto;
            gap: 1rem;
            padding: 1rem 0;
        }
        .divider {
            margin: 1rem 0;
        }
        .info {
            margin-bottom: 1rem;
        }
        .decor {
            display: none;
        }
    }
</style>
