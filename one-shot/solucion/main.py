import sys

sys.dont_write_bytecode = True

from banco_sangre.cli import main

if __name__ == "__main__":
    sys.exit(main())
