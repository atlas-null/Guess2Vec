# Constellation human review

Send each reviewer a fresh copy of blind.csv and these instructions. Keep key.csv and expected.md with the organizer until reviewers finish. No knowledge of agriculture is required. Take breaks between sections. It is fine to leave a question blank.

## Questions 001–070 · Everyday association

Read the first word and imagine a list of words that go with it. How soon would the partner come to mind? Think of places, uses, products or things commonly encountered together. Estimate the **smallest** top group where you would expect the partner to appear among roughly 1,440 nature, food and farming terms.

## Questions 071–110 · Similarity

Use the same scale. Here, ask whether the two are similar kinds of things. Consider how easily you could replace one with the other in a sentence.

For both sections, write 10, 15, 20, 30, 40, 50, outside or unsure in response. For example, 20 means you expect it in the top 20 but probably outside the top 15. These are rough judgments. If you cannot estimate a rank, write unsure and explain how closely they feel linked in notes. An everyday link can be strong in one direction and weaker in reverse.

## Questions 111–140 · Choose a direction

Imagine A and B at opposite ends of a line. Which side should the word lean toward? Enter A, B, tie or unsure. Both types of relationship count. Flag pairs where a different interpretation seems equally plausible.

For every question, optionally set confidence_1_to_3 to 1 (guess), 2 (fairly sure) or 3 (very sure). Use notes to flag unfamiliar, ambiguous or confusing terms. Save your own copy without changing IDs.

## Separate placement task

Use a copy of blind_placements.csv. Each group of five rows is a round. Read each axis from minus to plus. Fill x, y and z with numbers in steps of 0.1 whose squared sum is at most 1. Half rounds have no negative z. Leave all three cells empty to skip. Do not look at shipped_positions.csv before submitting. Those are the currently deployed model's positions, not human expectations.

## Organizer

Match by ID. Compare each median rank band with the key's upper bound and each majority direction with the proposed endpoint. Keep unsure separate from disagreement. Compare independent reviewers before revising expectations. Keep weak-consensus cases as ambiguity probes and report those separately. Collect placement coordinates before revealing the model positions. Keep the same questions and boards for all candidate models.
