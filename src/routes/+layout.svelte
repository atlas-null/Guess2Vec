<script lang="ts">
	import favicon from '#lib/assets/favicon.svg';
	import type { LayoutProps } from './$types';
	import '../global.css';
	import '@fontsource-variable/fira-code';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import Game from '#lib/Game.svelte';

	let { children }: LayoutProps = $props();

	// The game is mounted here rather than in the home route so that visiting About or Contact
	// only hides it: the round, score and scene are all still there on the way back.
	// It starts once the player first opens the home page, then stays for the rest of the visit.
	const onHome = $derived(page.route.id === '/');
	let gameStarted = $state(false);
	$effect.pre(() => {
		if (onHome) gameStarted = true;
	});
</script>

<nav>
    <a href={resolve('/about')} class="left">ABOUT</a>
    <a href={resolve('/')} class="logo">GUESS2VEC</a>
    <a href={resolve('/contact')} class="right">CONTACT</a>
</nav>

<svelte:head>
	<link rel="icon" href={favicon} />
</svelte:head>

{#if gameStarted || onHome}
	<Game active={onHome} />
{/if}
{@render children()}

<style>
    /* equal outer columns keep the logo exactly centered, whatever the side link lengths */
    nav {
        position: relative;
        z-index: 10; /* above the pages, so its shadow falls on them */
        box-sizing: border-box;
        height: var(--nav-height);
        display: grid;
        grid-template-columns: 1fr auto 1fr;
        align-items: center;
        column-gap: 1.5rem;
        padding: 0 2rem;
        background: var(--bg);
        box-shadow: 0 2px 8px rgb(0 0 0 / 0.35);
    }

    /* side links sit right next to the logo */
    .left {
        justify-self: end;
    }
    .right {
        justify-self: start;
    }

    nav a {
        padding: 0.4rem 0.8rem;
        border: 1px solid transparent;
        transition: color 0.4s;
        color: var(--text-muted);
        text-decoration: none;
    }

    a:hover {
        color: var(--accent-text);
    }

    .logo {
        font-size: 1.5rem;
        font-weight: bold;
        color: var(--text);
        /* no vertical padding: the logo has no hover outline, and this keeps the nav
           height set by the side links (the contact page relies on it) */
        padding-block: 0;
    }
    .logo:hover {
        border-color: transparent;
    }

    /* phones: tighter spacing and a smaller logo so all three fit on one line */
    @media (max-width: 600px) {
        nav {
            column-gap: 0.4rem;
            padding: 0 0.6rem;
        }
        nav a {
            padding: 0.3rem 0.4rem;
            font-size: 0.85rem;
        }
        .logo {
            font-size: 1.15rem;
        }
    }

</style>
