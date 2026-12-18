"""The sample's deploy command: appends the service name to control/deployed.txt; control/FAIL makes it exit 1."""
import os
import sys


def main(service):
    os.makedirs("control", exist_ok=True)
    if os.path.exists("control/FAIL"):
        return 1
    with open("control/deployed.txt", "a") as fh:
        fh.write(service + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
