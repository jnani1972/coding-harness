"""The sample's quiet-hours command: exit 3 (deploying not OK) while control/QUIET exists, else 0."""
import os
import sys

if os.path.exists("control/QUIET"):
    print("inside the quiet window", file=sys.stderr)
    sys.exit(3)
