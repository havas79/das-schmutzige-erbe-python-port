"""Entry point: python -m erbe2 [--integer-scaling <true|false>]"""
import sys

from .game import main

sys.exit(main())
