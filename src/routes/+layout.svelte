<script lang="ts">
	import favicon from '#lib/assets/favicon.svg';
	import type { LayoutProps } from './$types';
	import '../global.css';
	import '@fontsource-variable/fira-code';
	import { resolve } from '$app/paths';

	let { children }: LayoutProps = $props();
</script>

<nav>
    <a href={resolve('/about')} class="left">ABOUT</a>
    <a href={resolve('/')} class="logo">GUESS2VEC</a>
    <a href={resolve('/contact')} class="right">CONTACT</a>
</nav>

<svelte:head>
	<link rel="icon" href={favicon} />
</svelte:head>

{@render children()}

<style>
    /* equal outer columns keep the logo exactly centered, whatever the side link lengths */
    nav {
        display: grid;
        grid-template-columns: 1fr auto 1fr;
        align-items: center;
        column-gap: 1.5rem;
        padding: 1rem 2rem;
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
        transition: border-color 0.2s, color 0.2s;
        border-radius: 6px;
        color: var(--text-muted);
        text-decoration: none;
    }

    a:hover {
        border-color: var(--accent-hover);
        color: var(--text);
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

</style>
