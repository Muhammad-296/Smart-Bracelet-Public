#!/usr/bin/env python3
"""Optional command-line training; needs only Python standard library."""
from pathlib import Path
from sensor_ai import train_directory

if __name__=='__main__':
    root=Path(__file__).resolve().parent
    print(train_directory(root/'data',root/'models'))
