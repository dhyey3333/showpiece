"""python -m showpiece build SPEC.json   (the same as the `showpiece` command)"""
import sys

from .cli import main

sys.exit(main())
