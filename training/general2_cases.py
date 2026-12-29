"""Generate blind General 2 files from the predeclared prompts."""
from general1_cases import BASE, main

EXTRA = BASE.with_name("general2")

if __name__ == "__main__":
    main(EXTRA,("Z","P","W"))
