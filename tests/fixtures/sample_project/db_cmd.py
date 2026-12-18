"""The sample's migration command: records `<mode> <file>` in control/db.txt; control/FAIL makes it exit 1."""
import os
import sys


def main(mode, file):
    os.makedirs("control", exist_ok=True)
    with open("control/db.txt", "a") as fh:
        fh.write(f"{mode} {file}\n")
    print(f"{mode} ran {file}")
    return 1 if os.path.exists("control/FAIL") else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
