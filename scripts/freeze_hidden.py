"""Draw the hidden seeds once. Run only after the generator is final."""
from nullshift.twin.freeze import freeze

if __name__ == "__main__":
    print([c.digest() for c in freeze()])
