<script lang="ts">
	import favicon from '#lib/assets/favicon.svg';
	import type { LayoutProps } from './$types';
	import '../global.css';
	import '@fontsource-variable/fira-code';

	let { children }: LayoutProps = $props();
</script>

<nav>
    <a href="/" class="logo">GUESS2VEC</a>
    <ul>
        <li><a href="/">HOME</a></li>
        <li><a href="/about">ABOUT</a></li>
        <li><a href="/contact">CONTACT</a></li>
    </ul>
</nav>

<svelte:head>
	<link rel="icon" href={favicon} />
</svelte:head>

{@render children()}

<style>
    nav {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 1rem 2rem;
        background: var(--bg);
    }

    ul {
        display: flex;
        gap: 1.5rem;
        list-style: none;
        margin: 0;
        padding: 0;
    }

    nav a {
        padding: 0.4rem 0.8rem;
        border: 1px solid transparent;
        transition: border-color 0.2s;
        border-radius: 6px;
        color: var(--text);
        text-decoration: none;
    }

    a:hover {
        border-color: var(--border);
    }

    .logo {
        font-weight: bold;
    }
    .logo:hover {
        border-color: transparent;
    }

</style>
