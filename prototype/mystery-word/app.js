import { loadData, makeRound, randomRound, lookup, scoreGuess, seededRng, wordBank, NEIGHBORHOOD } from './game.js';

const $ = (id) => document.getElementById(id);
const fmt = (x) => x.toFixed(3);

let data, round, guesses, finished, bank;

// ?word=cow forces a mystery word, ?seed=123 replays a random sequence,
// ?n=150 sets the neighborhood size (how many words sit inside the bounds).
const params = new URLSearchParams(location.search);
const size = Math.max(2, Number(params.get('n')) || NEIGHBORHOOD);
const rng = params.has('seed') ? seededRng(Number(params.get('seed'))) : Math.random;

function startRound() {
	const forced = params.get('word');
	let note = '';
	round = null;
	if (forced && !guesses) {
		const i = lookup(data, forced);
		round = i >= 0 ? makeRound(data, i, size) : null;
		if (!round) note = `Can't build a round for "${forced}", picked a random word.`;
	}
	round ??= randomRound(data, rng, size);
	bank = wordBank(data, round, 20, rng);
	$('bank-note').textContent = `(${bank.length} words within the bounds, in random order)`;
	guesses = new Map();
	finished = false;
	const [a, b] = round.bounds;
	$('bound-a').textContent = data.labels[a];
	$('bound-b').textContent = data.labels[b];
	$('bound-a-sim').textContent = fmt(round.sims[a]);
	$('bound-b-sim').textContent = fmt(round.sims[b]);
	$('radius').textContent = fmt(round.radius);
	$('answer').hidden = true;
	$('guess').disabled = false;
	$('guess').value = '';
	$('guess').focus();
	$('message').textContent = note;
	render();
}

function render() {
	$('bank').replaceChildren(
		...bank.map((i) => {
			const li = document.createElement('li');
			if (guesses.has(i)) li.className = 'guessed';
			li.textContent = data.labels[i] + (guesses.has(i) ? ' ✓' : '');
			return li;
		})
	);
	const all = [...guesses.values()];
	const within = all.filter((g) => g.within).sort((x, y) => y.sim - x.sim);
	const outside = all.filter((g) => !g.within).sort((x, y) => x.order - y.order);
	// The mystery word is the reference point: its similarity to itself is 1.000.
	$('target').innerHTML = '<span class="rank">★</span><span class="word"></span><span class="bar"><span style="width:100%"></span></span><span class="num">1.000</span><span class="gap">gap 0.000</span>';
	$('target').querySelector('.word').textContent = finished ? `${data.labels[round.mystery]} (mystery word)` : '??? (mystery word)';
	$('within').replaceChildren(
		...within.map((g, k) => {
			const li = document.createElement('li');
			li.className = [g.solved && 'solved', g.order === all.length - 1 && 'latest'].filter(Boolean).join(' ');
			const fill = Math.min(1, Math.max(0, (g.sim - round.radius) / (1 - round.radius)));
			li.innerHTML = `<span class="rank">${k + 1}</span><span class="word"></span><span class="bar"><span style="width:${(fill * 100).toFixed(1)}%"></span></span><span class="num">${fmt(g.sim)}</span><span class="gap">gap ${fmt(1 - g.sim)}</span>`;
			li.querySelector('.word').textContent = data.labels[g.index];
			return li;
		})
	);
	$('outside').replaceChildren(
		...outside.map((g) => {
			const li = document.createElement('li');
			if (g.order === all.length - 1) li.className = 'latest';
			li.textContent = data.labels[g.index];
			return li;
		})
	);
	$('within-count').textContent = within.length ? `(${within.length})` : '';
	$('outside-count').textContent = outside.length ? `(${outside.length})` : '';
}

function guess(text) {
	if (finished) return;
	const i = lookup(data, text);
	const msg = $('message');
	if (i < 0) {
		msg.textContent = `"${text.trim()}" isn't in the vocabulary. Not counted.`;
		return;
	}
	const label = data.labels[i];
	if (guesses.has(i)) {
		msg.textContent = `Already guessed ${label}.`;
		return;
	}
	const g = { ...scoreGuess(round, i), order: guesses.size };
	guesses.set(i, g);
	if (g.solved) {
		msg.textContent = `Solved! The mystery word was ${label}, in ${guesses.size} guesses.`;
		finish();
	} else if (g.within) {
		msg.textContent = `${label}: within bounds, ${fmt(g.sim)} (gap ${fmt(1 - g.sim)} to the mystery word).`;
	} else {
		msg.textContent = `${label}: outside the bounds.`;
	}
	render();
}

function finish() {
	finished = true;
	$('guess').disabled = true;
	$('answer').innerHTML =
		'<h2>Answer</h2><p><strong></strong></p><h2>Top 20 guesses</h2><p class="dim">✓ = you guessed it</p><ol class="top"></ol>';
	$('answer').querySelector('strong').textContent = data.labels[round.mystery];
	$('answer').querySelector('ol').replaceChildren(
		...round.neighborhood.slice(0, 20).map((i) => {
			const li = document.createElement('li');
			if (guesses.has(i)) li.className = 'guessed';
			li.innerHTML = '<span class="word"></span><span class="num"></span>';
			li.querySelector('.word').textContent = data.labels[i] + (guesses.has(i) ? ' ✓' : '');
			li.querySelector('.num').textContent = fmt(round.sims[i]);
			return li;
		})
	);
	$('answer').hidden = false;
	render(); // show the mystery word in the pinned reference row
}

$('guess-form').addEventListener('submit', (e) => {
	e.preventDefault();
	guess($('guess').value);
	$('guess').value = '';
});
$('reveal').addEventListener('click', () => {
	if (!finished) $('message').textContent = 'Revealed.';
	finish();
});
$('new-round').addEventListener('click', startRound);

try {
	data = await loadData();
	$('model').textContent = `${data.meta.run_id} · ${data.count.toLocaleString()} words · neighborhood ${size}`;
	for (const el of document.querySelectorAll('button, input')) el.disabled = false;
	startRound();
} catch (err) {
	$('message').textContent = `Failed to load data: ${err.message}`;
}
