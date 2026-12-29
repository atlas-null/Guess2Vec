"""Expand the General 1 selection with terms drawn from its Wikipedia pages."""
import select_general1 as previous
import general1_inputs
from general1_parts import checkpoints, read_rows

DEST = previous.DEST.with_name("general-gen002")


if __name__ == "__main__":
    rows = (row for path in checkpoints("wiki") for row in read_rows(path))
    previous.main(DEST, previous.DEST, 250, 550, rows)
    general1_inputs.main("wiki", DEST, 2500)
