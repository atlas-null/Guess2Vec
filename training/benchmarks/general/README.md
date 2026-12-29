# General 0 blind review

Give reviewers copies of blind.csv and blind_placements.csv. Keep key.csv and boards.csv with the organizer. These are proposed questions, with no human judgments yet. Leave uncertain answers blank or write unsure. Record alternative senses in notes.

## Word questions

For similarity, judge whether word and A are similar kinds of things. For association, judge how readily A comes to mind when you hear word, including locations, materials, products and functions. Imagine a vocabulary of about 1,500 familiar game words. Enter the smallest plausible rank band from 10, 15, 20, 30, 40, 50 or outside. For direction, choose A, B or tie using both similarity and association. Confidence ranges from 1 (guess) to 3 (sure).

## Placements

Each group of five rows is one board. Place each word along all three axes from minus to plus in steps of 0.1. Keep x² + y² + z² at most 1. For half boards z is at least zero. Leave all three coordinates blank to skip.

## Organizer protocol

There are eight themes per split. Each has two similarity questions, four associations, one provisional direction, one disputed or ambiguous direction and five placement words. Themes are held out together. Familiar words may recur across themes. Keep the eval split out of tuning and selection. Freeze these files before fitting. Do not use the key in preprocessing.

The numerical key contains provisional upper rank bounds. Report rank hit rates separately by task on a fixed candidate vocabulary. Compare provisional directions with the preferred endpoint. Keep review items separate from accuracy. For human responses report rank medians, majority choices, ambiguity and agreement before scoring models. Report missing vocabulary and frontend exclusions separately, with matched coverage when comparing models. Keep boards fixed. Measure Euclidean distance to each independent human placement and share within 0.35 separately for half and full boards. Report human-to-human distances too. Do not substitute model positions for reviewer answers.
